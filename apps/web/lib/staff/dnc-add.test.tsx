import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/businesses/x" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { DncAddCard } from "@/components/v2/app/staff/DncAddCard";

import { apiControl, sampleControl } from "./controls";

const T = "00000000-0000-4000-8000-000000000001";
const reason = (confirm?: string) => ({ code: "customer_asked", text: "The person rang us to complain", ...(confirm !== undefined ? { confirm } : {}) });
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

describe("staff do-not-call add (C1's #1576)", () => {
  it("sends the API's own body: the phone, the reason and DO-NOT-CALL", async () => {
    apiRequest.mockResolvedValue({ id: "e", state: "active", reason: "stack19_complaint" });
    await apiControl("tok", { kind: "dnc_add", tenantId: T, phone: "+91 98480 12321" }, reason("DO-NOT-CALL"));
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/businesses/${T}/do-not-call`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "customer_asked", reason_text: "The person rang us to complain", confirm: "DO-NOT-CALL", phone: "+91 98480 12321" }) });
  });

  it("the sample refuses what the database refuses: owner and support (not finance), the exact word, a phone that looks like one", () => {
    const r = { kind: "dnc_add" as const, tenantId: T, phone: "9848012321" };
    expect(errOf(() => sampleControl(r, reason("DO-NOT-CALL"), "owner", none))).toBeNull();
    expect(errOf(() => sampleControl(r, reason("DO-NOT-CALL"), "support", none))).toBeNull();
    expect(errOf(() => sampleControl(r, reason("DO-NOT-CALL"), "finance", none))).toBe("forbidden");
    expect(errOf(() => sampleControl(r, reason("do-not-call"), "owner", none))).toBe("confirm_mismatch");
    expect(errOf(() => sampleControl({ ...r, phone: "call me" }, reason("DO-NOT-CALL"), "owner", none))).toBe("phone_invalid");
  });

  it("the server action passes only what the card could have made", async () => {
    vi.resetModules();
    vi.doUnmock("@/app/staff/control-actions");
    const { checkRequest } = await import("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "dnc_add", tenantId: T, phone: " +91 98480 12321 " })).toEqual({ kind: "dnc_add", tenantId: T, phone: "+91 98480 12321" });
    expect(await checkRequest({ kind: "dnc_add", tenantId: "nope", phone: "9848012321" })).toBeNull();
    expect(await checkRequest({ kind: "dnc_add", tenantId: T, phone: "<b>1</b>" })).toBeNull();
  });

  it("the card says the business reads the reason and that staff only add, never remove", () => {
    const html = renderToStaticMarkup(<DncAddCard tenantId={T} />);
    expect(html).toContain('data-part="dnc-add"');
    expect(html).toContain("Staff can only add, never remove");
    expect(html).not.toMatch(/Remove a number/);
  });

  it("the dialog checks the phone first, then sends with the reason and the typed word", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    render(<DncAddCard tenantId={T} />);
    fireEvent.click(screen.getByRole("button", { name: "Add a number after a complaint" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("The business sees this entry and your reason");
    fireEvent.change(screen.getByLabelText("The phone number of the person who complained"), { target: { value: "call me" } });
    fireEvent.click(screen.getByLabelText("The business asked me to look"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "The person rang us to complain" } });
    fireEvent.change(screen.getByLabelText("Type DO-NOT-CALL to confirm"), { target: { value: "DO-NOT-CALL" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Digits, with or without +91");
    expect(controlAction).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("The phone number of the person who complained"), { target: { value: "+91 98480 12321" } });
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    await waitFor(() => expect(controlAction).toHaveBeenCalledWith({ kind: "dnc_add", tenantId: T, phone: "+91 98480 12321" }, "customer_asked", "The person rang us to complain", "DO-NOT-CALL"));
  });
});
