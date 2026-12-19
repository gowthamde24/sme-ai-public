import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/platform" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { PlatformSwitches } from "@/components/v2/app/staff/PlatformSwitches";

import { apiControl, sampleControl } from "./controls";
import { parsePlatformSwitches, samplePlatformSettingsJson } from "./platform-settings";

const reason = (confirm: string) => ({ code: "customer_asked", text: "The owner decided it in writing", confirm });
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
  controlAction.mockReset();
});

describe("platform settings in the console (C1's PR-10)", () => {
  it("sends the API's own routes and bodies", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "terms_gate", enabled: false }, reason("TERMS"));
    await apiControl("tok", { kind: "billing_switch", key: "lapse_erasure", enabled: true }, reason("LAPSE_ERASURE"));
    await apiControl("tok", { kind: "plan_allowance", plan: "early_access", callMinutes: 300, messages: 1000 }, reason("ALLOWANCE"));
    expect(apiRequest.mock.calls.map((c) => [c[0], JSON.parse(c[2].body)])).toEqual([
      ["/v1/admin/settings/terms", { reason_code: "customer_asked", reason_text: "The owner decided it in writing", confirm: "TERMS", enabled: false }],
      ["/v1/admin/settings/billing-switch", { reason_code: "customer_asked", reason_text: "The owner decided it in writing", confirm: "LAPSE_ERASURE", key: "lapse_erasure", enabled: true }],
      ["/v1/admin/settings/plan-allowance", { reason_code: "customer_asked", reason_text: "The owner decided it in writing", confirm: "ALLOWANCE", plan: "early_access", call_minutes: 300, messages: 1000 }],
    ]);
  });

  it("the sample: the staff Owner only, each with its word, the table's bounds", () => {
    const code = (run: () => unknown) => {
      try {
        run();
        return null;
      } catch (e) {
        return (e as { code?: string }).code;
      }
    };
    expect(code(() => sampleControl({ kind: "terms_gate", enabled: true }, reason("TERMS"), "support", () => null))).toBe("forbidden");
    expect(code(() => sampleControl({ kind: "billing_switch", key: "billing_enforced", enabled: true }, reason("BILLING"), "owner", () => null))).toBe("confirm_mismatch");
    expect(code(() => sampleControl({ kind: "billing_switch", key: "billing_enforced", enabled: true }, reason("BILLING_ENFORCED"), "owner", () => null))).toBeNull();
    expect(code(() => sampleControl({ kind: "plan_allowance", plan: "payg", callMinutes: 100_001, messages: 0 }, reason("ALLOWANCE"), "owner", () => null))).toBe("validation_error");
  });

  it("the card: states for everyone, the owner's-decision warning on the two billing switches, buttons for the Owner", () => {
    const s = parsePlatformSwitches(samplePlatformSettingsJson());
    const { container } = render(<PlatformSwitches s={s} owner />);
    expect(container.querySelector('[data-part="terms-state"]')).toHaveTextContent("Asked");
    expect(container.querySelector('[data-switch="billing_enforced"]')).toHaveTextContent("OWNER'S DECISION");
    for (const p of ["terms-switch", "billing_enforced-switch", "lapse_erasure-switch", "allowance-change"]) expect(container.querySelector(`[data-part="${p}"]`), p).not.toBeNull();
    cleanup();
    const ro = render(<PlatformSwitches s={s} owner={false} />);
    expect(ro.container.querySelectorAll("[data-part$='-switch'], [data-part='allowance-change']")).toHaveLength(0);
  });

  it("the allowance dialog sends two whole numbers", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    render(<PlatformSwitches s={parsePlatformSwitches(samplePlatformSettingsJson())} owner />);
    fireEvent.click(document.querySelector('[data-part="allowance-change"]') as HTMLElement);
    await screen.findByRole("dialog");
    fireEvent.change(document.querySelector('[data-part="allowance-minutes"]') as HTMLElement, { target: { value: "300" } });
    fireEvent.change(document.querySelector('[data-part="allowance-messages"]') as HTMLElement, { target: { value: "1,000" } });
    fireEvent.click(document.querySelector('input[type="radio"][value="customer_asked"]') as HTMLElement);
    fireEvent.change(document.querySelector("textarea") as HTMLElement, { target: { value: "The owner decided it" } });
    fireEvent.change(document.querySelector('[data-part="confirm"]') as HTMLElement, { target: { value: "ALLOWANCE" } });
    fireEvent.submit(document.querySelector('[data-part="control-form"]') as HTMLElement);
    await waitFor(() => expect(controlAction).toHaveBeenCalled());
    expect(controlAction.mock.calls[0]![0]).toEqual({ kind: "plan_allowance", plan: "payg", callMinutes: 300, messages: 1000 });
  });
});
