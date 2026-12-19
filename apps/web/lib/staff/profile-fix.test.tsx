import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/businesses/x" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { BusinessControls } from "@/components/v2/app/staff/BusinessControls";

import { apiControl, checkPatch, parseControls, sampleControl, sampleControlsJson } from "./controls";

const T = "00000000-0000-4000-8000-000000000001";
const reason = { code: "customer_asked", text: "The owner sent the new GST papers" };
const BILL = { legal_name: "Lakshmi Silks Pvt Ltd", address: "12 Main Road", city: "Guntur", state_code: "37", pin: "522001" };
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
  controlAction.mockReset();
});

describe("correct the profile (C1's PR-9)", () => {
  it("sends only what was typed, in the API's own keys", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "profile_fix", tenantId: T, patch: { city: "Guntur", billing: BILL } }, reason);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/businesses/${T}/profile`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "customer_asked", reason_text: "The owner sent the new GST papers", city: "Guntur", billing: BILL }) });
  });

  it("the patch check: at least one part, a real GSTIN shape, billing all five, never a clearing value", () => {
    expect(checkPatch({})).toBeNull();
    expect(checkPatch({ name: "  " })).toBeNull();
    expect(checkPatch({ gstin: "36aabcu9603r1zm" })).toEqual({ gstin: "36AABCU9603R1ZM" });
    expect(checkPatch({ gstin: "36AABCU9603R1Z" })).toBeNull();
    expect(checkPatch({ city: null })).toBeNull();
    expect(checkPatch({ billing: { ...BILL, pin: "52200" } })).toBeNull();
    expect(checkPatch({ billing: { ...BILL, state_code: "40" } })).toBeNull();
    expect(checkPatch({ billing: { legal_name: "x", address: "y", city: "z", state_code: "36" } })).toBeNull();
    expect(checkPatch({ type: "salon" })).toBeNull();
  });

  it("the sample: owner and support; finance and viewer refused", () => {
    const r = { kind: "profile_fix", tenantId: T, patch: { name: "Lakshmi Silks" } } as const;
    expect(() => sampleControl(r, reason, "support", () => null)).not.toThrow();
    expect(() => sampleControl(r, reason, "finance", () => null)).toThrow();
  });

  it("the button for owner and support; the dialog sends only the filled boxes", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    const c = parseControls(sampleControlsJson(T));
    const { container } = render(<BusinessControls c={c} owner={false} support />);
    expect(container.querySelectorAll('[data-part="profile-fix"]')).toHaveLength(1);
    fireEvent.click(container.querySelector('[data-part="profile-fix"]') as HTMLElement);
    await screen.findByRole("dialog");
    fireEvent.change(document.querySelector('[data-part="profile-town"]') as HTMLElement, { target: { value: " Guntur " } });
    fireEvent.click(document.querySelector('input[type="radio"][value="customer_asked"]') as HTMLElement);
    fireEvent.change(document.querySelector("textarea") as HTMLElement, { target: { value: "The owner asked by e-mail" } });
    fireEvent.submit(document.querySelector('[data-part="control-form"]') as HTMLElement);
    await waitFor(() => expect(controlAction).toHaveBeenCalled());
    expect(controlAction.mock.calls[0]![0]).toEqual({ kind: "profile_fix", tenantId: T, patch: { city: "Guntur" } });
    cleanup();
    const none = render(<BusinessControls c={c} owner={false} />);
    expect(none.container.querySelectorAll('[data-part="profile-fix"]')).toHaveLength(0);
  });
});
