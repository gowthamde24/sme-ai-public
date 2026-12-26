// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseSendLog, parseSendSettings, sendPatchBody, whatsappMissing } from "@/lib/api/send-on-request";
import { SAMPLE_SEND_LOG, SAMPLE_SEND_SETTINGS } from "@/lib/send-on-request-sample";

import { makeT } from "../words";
import { SendLogList } from "./SendLogList";
import { SendSettingsForm } from "./SendSettingsForm";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("so.")));
const settings = { ...SAMPLE_SEND_SETTINGS, types: { photos: false, catalogue: false, booking_details: false, quote: false } };
const wire = { types: { photos: { on: true } }, daily_limit_per_customer: 5, sending: { connected: false, reason: "sending_off" } };

describe("send on request: the API's answers (send-on-request.md)", () => {
  it("a type the answer does not name reads off; connected has no reason; a change is only what changed", () => {
    expect(parseSendSettings(wire)).toEqual({ types: { photos: true, catalogue: false, booking_details: false, quote: false }, dailyLimit: 5, sending: { connected: false, reason: "sending_off" } });
    expect(parseSendSettings({ ...wire, sending: { connected: true, reason: null } }).sending.reason).toBeNull();
    expect(whatsappMissing(parseSendSettings(wire)), "every switch off is not a missing WhatsApp").toBe(false);
    expect(whatsappMissing(parseSendSettings({ ...wire, sending: { connected: true, reason: null } }))).toBe(false);
    expect(whatsappMissing(parseSendSettings({ ...wire, sending: { connected: false, reason: "whatsapp_not_connected" } }))).toBe(true);
    expect(sendPatchBody({ types: { quote: true } })).toEqual({ types: { quote: { on: true } } });
    expect(sendPatchBody({ dailyLimit: 3 })).toEqual({ daily_limit_per_customer: 3 });
    for (const bad of [{}, { dailyLimit: 0 }, { dailyLimit: 21 }, { types: { money: true } as never }]) expect(() => sendPatchBody(bad)).toThrow();
  });
  it("the log keeps going past one bad row, and a reason it does not know is not guessed", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const row = { id: "11111111-1111-4111-8111-111111111111", at: "2026-12-01T05:00:00Z", lead_id: "11111111-1111-4111-8111-111111111111", name: null, type: "quote", what: [], outcome: "not_sent", reason: "new_reason" };
    expect(parseSendLog({ items: [row, { id: "x" }], next_cursor: null }).items.map((r) => r.reason)).toEqual([null]);
  });
});

describe("the switches", () => {
  it("one tick and one plain line for each of the four; the screen shows what the API answered", async () => {
    const save = vi.fn(async () => ({ ok: true as const, data: { ...settings, types: { ...settings.types, quote: true } } }));
    render(<SendSettingsForm words={words} initial={settings} canChange save={save} />);
    expect(screen.getAllByRole("checkbox")).toHaveLength(4);
    expect(screen.getByText(/Made only from your saved prices/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: /A quote/ }));
    expect(save).toHaveBeenCalledWith({ types: { quote: true } });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    expect(screen.getByRole("checkbox", { name: /A quote/ })).toBeChecked();
    expect(document.body.textContent).not.toMatch(/\bso\.[a-z_.]+/);
  });
  it("a refusal leaves the tick as it was and says why; without the Owner nothing can be changed", async () => {
    render(<SendSettingsForm words={words} initial={settings} canChange save={async () => ({ ok: false, error: "mfa" })} />);
    fireEvent.click(screen.getByRole("checkbox", { name: /Photos/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("authenticator code first");
    expect(screen.getByRole("checkbox", { name: /Photos/ })).not.toBeChecked();
    cleanup();
    render(<SendSettingsForm words={words} initial={settings} canChange={false} />);
    for (const c of screen.getAllByRole("checkbox")) expect(c).toBeDisabled();
    expect(screen.getByRole("combobox")).toBeDisabled();
    expect(screen.getByText("Only the Owner can change these.")).toBeInTheDocument();
  });
});

describe("what was asked for", () => {
  it("who, what, what happened and why; only a held one offers the draft", () => {
    render(<SendLogList log={SAMPLE_SEND_LOG} base="/app/tenants/T" lang="en" t={makeT(words)} cursor={null} path="/p" />);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent(/Sample Person A.*Photos: Sample maroon saree.*Not sent.*WhatsApp sending is not connected/);
    expect(within(rows[0]).queryByRole("link", { name: "Open the draft in Chats" })).toBeNull();
    expect(rows[1]).toHaveTextContent(/No name yet.*A quote.*Asked you.*It is about money/);
    expect(within(rows[1]).getByRole("link", { name: "Open the draft in Chats" })).toHaveAttribute("href", "/app/tenants/T/chats/00000000-0000-4000-8000-000000000012");
  });
});

describe("When a caller asks for photos (C1's on_call, 26 Dec 2026)", () => {
  const wordsCall = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("so.") || k.startsWith("sor.call.")));
  const BASE = "/app/tenants/22222222-2222-4222-8222-222222222222";
  const withCall = (samples: "todo" | "whatsapp", blockedBy: "whatsapp_not_connected" | "automatic_sending_off" | "first_message_not_approved" | null = null) => ({ ...settings, onCall: { samples, blockedBy } });

  it("reads on_call leniently: null, absent or an unknown choice = no row; an unknown reason = no reason", () => {
    expect(parseSendSettings({ ...wire, on_call: null }).onCall).toBeUndefined();
    expect(parseSendSettings(wire).onCall).toBeUndefined();
    expect(parseSendSettings({ ...wire, on_call: { samples: "carrier_pigeon", blocked_by: null } }).onCall).toBeUndefined();
    expect(parseSendSettings({ ...wire, on_call: "yes" }).onCall).toBeUndefined();
    expect(parseSendSettings({ ...wire, on_call: { samples: "whatsapp", blocked_by: "automatic_sending_off" } }).onCall).toEqual({ samples: "whatsapp", blockedBy: "automatic_sending_off" });
    expect(parseSendSettings({ ...wire, on_call: { samples: "todo", blocked_by: "something_new" } }).onCall).toEqual({ samples: "todo", blockedBy: null });
  });
  it("sends on_call only when the owner changed that row, alone or with the others; never an unknown choice", () => {
    expect(sendPatchBody({ onCall: { samples: "whatsapp" } })).toEqual({ on_call: { samples: "whatsapp" } });
    expect(sendPatchBody({ dailyLimit: 3, onCall: { samples: "todo" } })).toEqual({ daily_limit_per_customer: 3, on_call: { samples: "todo" } });
    expect(sendPatchBody({ dailyLimit: 3 })).not.toHaveProperty("on_call");
    expect(() => sendPatchBody({ onCall: { samples: "pigeon" as never } })).toThrow();
  });
  it("no row without on_call (an API without it)", () => {
    render(<SendSettingsForm words={wordsCall} initial={settings} canChange save={vi.fn()} base={BASE} />);
    expect(document.querySelector('[data-part="on-call"]')).toBeNull();
    expect(screen.queryByText("When a caller asks for photos")).toBeNull();
  });
  it("two round choices, the to-do chosen by default; the Owner changes and the save carries only on_call", async () => {
    const save = vi.fn(async () => ({ ok: true as const, data: withCall("whatsapp") }));
    render(<SendSettingsForm words={wordsCall} initial={withCall("todo")} canChange save={save} base={BASE} />);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(2);
    expect(screen.getByRole("radio", { name: "Make a to-do for me" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "Send photos on WhatsApp" }));
    expect(save).toHaveBeenCalledWith({ onCall: { samples: "whatsapp" } });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    expect(screen.getByRole("radio", { name: "Send photos on WhatsApp" })).toBeChecked();
  });
  it("an Admin only reads: both choices are off and nothing can be saved", () => {
    const save = vi.fn();
    render(<SendSettingsForm words={wordsCall} initial={withCall("whatsapp")} canChange={false} save={save} base={BASE} />);
    for (const r of screen.getAllByRole("radio")) expect(r).toBeDisabled();
    expect(screen.getByRole("radio", { name: "Send photos on WhatsApp" })).toBeChecked();
    expect(save).not.toHaveBeenCalled();
  });
  it("what blocks it is said in plain words, with the link to where it is fixed (the last one needs no link)", () => {
    const { unmount } = render(<SendSettingsForm words={wordsCall} initial={withCall("whatsapp", "whatsapp_not_connected")} canChange save={vi.fn()} base={BASE} />);
    expect(document.querySelector('[data-part="on-call-blocked"]')).toHaveTextContent("Nothing can go until WhatsApp is connected.");
    expect(screen.getByRole("link", { name: "Connect WhatsApp" })).toHaveAttribute("href", `${BASE}/integrations/whatsapp`);
    unmount();
    const b = render(<SendSettingsForm words={wordsCall} initial={withCall("whatsapp", "automatic_sending_off")} canChange save={vi.fn()} base={BASE} />);
    expect(document.querySelector('[data-part="on-call-blocked"]')).toHaveTextContent("Every message waits for your OK.");
    expect(screen.getByRole("link", { name: "Change automatic sending" })).toHaveAttribute("href", `${BASE}/settings/all?from=assistant&section=agent`);
    b.unmount();
    render(<SendSettingsForm words={wordsCall} initial={withCall("whatsapp", "first_message_not_approved")} canChange save={vi.fn()} base={BASE} />);
    expect(document.querySelector('[data-part="on-call-blocked"]')).toHaveTextContent("Only callers who wrote to you on WhatsApp in the last 24 hours get photos.");
    expect(document.querySelector('[data-part="on-call-blocked"] a')).toBeNull();
  });
  it("no blocking sentence while nothing blocks", () => {
    render(<SendSettingsForm words={wordsCall} initial={withCall("whatsapp")} canChange save={vi.fn()} base={BASE} />);
    expect(document.querySelector('[data-part="on-call-blocked"]')).toBeNull();
  });
});

describe("the action passes on_call through", () => {
  it("the Owner's save of the new row reaches the API as on_call only", async () => {
    vi.resetModules();
    const put = vi.fn(async () => parseSendSettings({ ...wire, on_call: { samples: "whatsapp", blocked_by: null } }));
    vi.doMock("@/lib/api/send-on-request", async (orig) => ({ ...(await orig<typeof import("@/lib/api/send-on-request")>()), putSendSettings: put }));
    vi.doMock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
    vi.doMock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: "owner" }) }));
    vi.doMock("@/lib/screens/flag", async (orig) => ({ ...(await orig<typeof import("@/lib/screens/flag")>()), sendOnRequestScreens: () => "on" }));
    vi.doMock("next/cache", () => ({ revalidatePath: () => undefined }));
    const { saveSendOnRequestAction } = await import("@/app/app/tenants/[tenantId]/integrations/whatsapp/send-on-request/actions");
    const r = await saveSendOnRequestAction("22222222-2222-4222-8222-222222222222", { onCall: { samples: "whatsapp" } });
    expect(r.ok).toBe(true);
    expect(put).toHaveBeenCalledWith("tok", "22222222-2222-4222-8222-222222222222", { onCall: { samples: "whatsapp" } });
    vi.resetModules();
  });
});
