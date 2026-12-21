import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/numbers" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { PlatformSwitches } from "@/components/v2/app/staff/PlatformSwitches";

import { apiControl, sampleControl } from "./controls";
import { parsePlatformSwitches, samplePlatformSettingsJson as samplePlatformJson } from "./platform-settings";

const reason = (confirm?: string) => ({ code: "incident", text: "Meta quality alarm on the shared number", ...(confirm !== undefined ? { confirm } : {}) });
const errOf = (run: () => unknown) => {
  try {
    run();
    return null;
  } catch (e) {
    return (e as { code?: string }).code ?? "thrown";
  }
};
const none = () => null;
afterEach(() => {
  cleanup();
  controlAction.mockReset();
  apiRequest.mockReset();
});

describe("the platform switches read (C1's GET /v1/admin/platform/settings)", () => {
  it("reads the picker and the WhatsApp switch; a missing part is 'not said', never a guess", () => {
    expect(parsePlatformSwitches(samplePlatformJson())).toEqual({ picker: { enabled: true, dailyCap: 10, maxPerWorkspace: 1, today: 3 }, outboxOn: true, numberRentOn: true, termsRequired: true, billingEnforced: false, lapseErasure: false, plans: [{ id: "payg", name: "Pay per use", minutes: null, onSale: true }] });
    expect(parsePlatformSwitches({ flags: {}, picker: null })).toEqual({ picker: null, outboxOn: null, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] });
    expect(parsePlatformSwitches({ flags: { outbox_enabled: false }, picker: { enabled: false, daily_cap: 5 } })).toEqual({ picker: { enabled: false, dailyCap: 5, maxPerWorkspace: null, today: null }, outboxOn: false, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] });
    expect(() => parsePlatformSwitches({ picker: { enabled: "yes", daily_cap: 5 } })).toThrow(/picker.enabled/);
  });
});

describe("the two changes (C1's PR-2: POST /v1/admin/settings/picker and /whatsapp-outbox)", () => {
  it("sends the API's own body: enabled, daily_cap, the reason and the typed word", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "picker", enabled: false, dailyCap: 10 }, reason("PICKER"));
    expect(apiRequest).toHaveBeenLastCalledWith("/v1/admin/settings/picker", "tok", { method: "POST", body: JSON.stringify({ reason_code: "incident", reason_text: "Meta quality alarm on the shared number", confirm: "PICKER", enabled: false, daily_cap: 10 }) });
    await apiControl("tok", { kind: "outbox", enabled: false }, reason("WHATSAPP-OFF"));
    expect(apiRequest).toHaveBeenLastCalledWith("/v1/admin/settings/whatsapp-outbox", "tok", { method: "POST", body: JSON.stringify({ reason_code: "incident", reason_text: "Meta quality alarm on the shared number", confirm: "WHATSAPP-OFF", enabled: false }) });
  });
  it("the sample refuses what the database refuses: the Owner only, the right word, a cap of 1 to 50", () => {
    expect(errOf(() => sampleControl({ kind: "picker", enabled: false, dailyCap: 10 }, reason("PICKER"), "owner", none))).toBeNull();
    expect(errOf(() => sampleControl({ kind: "picker", enabled: false, dailyCap: 10 }, reason("PICKER"), "support", none))).toBe("forbidden");
    expect(errOf(() => sampleControl({ kind: "picker", enabled: false, dailyCap: 10 }, reason("picker"), "owner", none))).toBe("confirm_mismatch");
    expect(errOf(() => sampleControl({ kind: "picker", enabled: true, dailyCap: 51 }, reason("PICKER"), "owner", none))).toBe("validation_error");
    expect(errOf(() => sampleControl({ kind: "outbox", enabled: false }, reason("WHATSAPP-OFF"), "owner", none))).toBeNull();
    expect(errOf(() => sampleControl({ kind: "outbox", enabled: false }, reason("WHATSAPP-ON"), "owner", none))).toBe("confirm_mismatch");
    expect(errOf(() => sampleControl({ kind: "outbox", enabled: true }, reason("WHATSAPP-ON"), "owner", none))).toBeNull();
    expect(errOf(() => sampleControl({ kind: "outbox", enabled: true }, reason("WHATSAPP-ON"), "finance", none))).toBe("forbidden");
  });
  it("the server action passes only what the card could have made", async () => {
    vi.resetModules();
    vi.doUnmock("@/app/staff/control-actions");
    const { checkRequest } = await import("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "picker", enabled: true, dailyCap: 20 })).toEqual({ kind: "picker", enabled: true, dailyCap: 20 });
    expect(await checkRequest({ kind: "picker", enabled: true, dailyCap: 0 })).toBeNull();
    expect(await checkRequest({ kind: "picker", enabled: true, dailyCap: 2.5 })).toBeNull();
    expect(await checkRequest({ kind: "picker", enabled: "on", dailyCap: 5 })).toBeNull();
    expect(await checkRequest({ kind: "outbox", enabled: false })).toEqual({ kind: "outbox", enabled: false });
    expect(await checkRequest({ kind: "outbox" })).toBeNull();
  });
});

describe("the card", () => {
  it("everyone sees the state; only the Owner gets the buttons", () => {
    const s = parsePlatformSwitches(samplePlatformJson());
    const owner = renderToStaticMarkup(<PlatformSwitches s={s} owner />);
    expect(owner).toContain("On: businesses can pick a number");
    expect(owner).toContain("3 of 10 picked today (India day)");
    expect(owner).toContain("On: messages go out");
    for (const part of ["picker-switch", "picker-cap-change", "outbox-switch"]) expect(owner).toContain(`data-part="${part}"`);
    expect(owner).toContain("Stop all WhatsApp sending");
    const support = renderToStaticMarkup(<PlatformSwitches s={s} owner={false} />);
    expect(support).not.toContain("<button");
    expect(support).toContain("Only the staff Owner changes this.");
  });
  it("stopped WhatsApp reads as STOPPED and offers 'Start again' with WHATSAPP-ON; an unknown state offers no button", () => {
    const stopped = renderToStaticMarkup(<PlatformSwitches s={{ picker: null, outboxOn: false, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] }} owner />);
    expect(stopped).toContain("STOPPED: no WhatsApp message goes out");
    expect(stopped).toContain("Start WhatsApp sending again");
    expect(stopped).not.toContain('data-part="picker-switch"');
    const unknown = renderToStaticMarkup(<PlatformSwitches s={{ picker: null, outboxOn: null, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] }} owner />);
    expect(unknown).not.toContain("<button");
    expect(unknown).toContain("The API did not say");
  });
  it("Stop all WhatsApp sending: the reason and the typed WHATSAPP-OFF, then the request", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    render(<PlatformSwitches s={{ picker: null, outboxOn: true, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] }} owner />);
    fireEvent.click(screen.getByRole("button", { name: "Stop all WhatsApp sending" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("a new message made while it is stopped is refused");
    fireEvent.click(screen.getByLabelText("An incident or outage"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "Meta quality alarm" } });
    fireEvent.change(screen.getByLabelText("Type WHATSAPP-OFF to confirm"), { target: { value: "WHATSAPP-OFF" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    await waitFor(() => expect(controlAction).toHaveBeenCalledWith({ kind: "outbox", enabled: false }, "incident", "Meta quality alarm", "WHATSAPP-OFF"));
  });
  it("Change the daily cap: a whole number from 1 to 50, sent with the picker as it is", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    render(<PlatformSwitches s={{ picker: { enabled: true, dailyCap: 10, maxPerWorkspace: 1, today: 3 }, outboxOn: true, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] }} owner />);
    fireEvent.click(screen.getByRole("button", { name: "Change the daily cap" }));
    const cap = screen.getByLabelText("Daily cap (numbers per day)");
    expect(cap).toHaveValue("10");
    fireEvent.change(cap, { target: { value: "80" } });
    fireEvent.click(screen.getByLabelText("A support ticket"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "More shops this week" } });
    fireEvent.change(screen.getByLabelText("Type PICKER to confirm"), { target: { value: "PICKER" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("A whole number from 1 to 50.");
    expect(controlAction).not.toHaveBeenCalled();
    fireEvent.change(cap, { target: { value: "20" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    await waitFor(() => expect(controlAction).toHaveBeenCalledWith({ kind: "picker", enabled: true, dailyCap: 20 }, "support_ticket", "More shops this week", "PICKER"));
  });
});

describe("the monthly number rent switch (console walk, 21 Dec 2026)", () => {
  it("is on the Platform page for the staff Owner, and nowhere on one business's page", async () => {
    const { BusinessControls } = await import("@/components/v2/app/staff/BusinessControls");
    const { parseControls, sampleControlsJson } = await import("./controls");
    const s = parsePlatformSwitches(samplePlatformJson());
    const owner = renderToStaticMarkup(<PlatformSwitches s={s} owner />);
    expect(owner).toContain('data-part="number-rent-switch"');
    expect(owner).toContain("Charged to every business with a number");
    expect(renderToStaticMarkup(<PlatformSwitches s={s} owner={false} />)).not.toContain('data-part="number-rent-switch"');
    const shop = renderToStaticMarkup(<BusinessControls c={parseControls(sampleControlsJson("00000000-0000-4000-8000-000000000001"))} owner />);
    expect(shop).not.toMatch(/number-rent|whole platform/);
  });
});

describe("the free start next to the site's (21 Dec 2026)", () => {
  it("compares the e-mail-only amount while the phone step is off, the phone-step amount while it is on", async () => {
    const { parsePlatform } = await import("./platform-settings");
    const { PLAN_FACTS } = await import("@/lib/site/plans");
    const raw = samplePlatformJson();
    const at = (phone: boolean) => parsePlatform({ ...raw, signup: { ...raw.signup, phone_required: phone, email_only_paise: PLAN_FACTS.freeStart * 100 }, prices: { ...raw.prices, settings: { ...raw.prices.settings, free_start_paise: 10_000 } } }).prices.find((x) => x.label === "Free start credit")!;
    expect(at(false)).toMatchObject({ same: true });
    expect(at(true)).toMatchObject({ charged: "₹100", same: false });
  });
});

describe("a plan that is not sold (21 Dec 2026: only pay per use is on sale)", () => {
  const json = (only?: boolean) => ({ flags: {}, picker: null, prices: { plans: [{ id: "payg", name: "Pay per use" }, { id: "pro", name: "Pro", included_minutes: 300 }] }, ...(only === undefined ? {} : { api_flags: { pay_per_use_only: only } }) });
  it("follows the API's pay_per_use_only; not said = no mark", () => {
    const sale = (only?: boolean) => parsePlatformSwitches(json(only)).plans.map((p) => p.onSale);
    expect(sale(true)).toEqual([true, false]);
    expect(sale(false)).toEqual([true, true]);
    expect(sale()).toEqual([true, null]);
  });
  it("Pro says Not on sale and keeps its change button (a business may still be on it); pay per use has no mark", () => {
    render(<PlatformSwitches s={parsePlatformSwitches(json(true))} owner />);
    const row = (id: string) => document.querySelector(`[data-plan="${id}"]`)!;
    expect(row("pro")).toHaveTextContent("Not on sale");
    expect(row("pro").querySelector("button")).toHaveTextContent("Change allowance");
    expect(row("payg")).not.toHaveTextContent("Not on sale");
    cleanup();
    render(<PlatformSwitches s={parsePlatformSwitches(json())} owner />);
    expect(document.querySelector('[data-part="not-on-sale"]')).toBeNull();
  });
});
