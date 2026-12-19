import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { BusinessControls } from "@/components/v2/app/staff/BusinessControls";
import { SignupPlanCard } from "@/components/v2/app/staff/SignupPlanCard";

import { apiControl, parseControls, sampleControl, sampleControlsJson } from "./controls";
import { parseSignupPlan } from "./platform-settings";

const T = "00000000-0000-4000-8000-000000000001";
const reason = (confirm: string) => ({ code: "customer_asked", text: "The owner asked us by e-mail", confirm });
const PACKS = [{ id: "textiles", label: "Textiles" }, { id: "clinic", label: "Clinic" }, { id: "other", label: "Other" }];
const code = (run: () => unknown) => {
  try {
    run();
    return null;
  } catch (e) {
    return (e as { code?: string }).code;
  }
};
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
  controlAction.mockReset();
});

describe("P2-B: correct the business type (C1's #1621)", () => {
  it("sends the API's own body; owner and support, with PACK", async () => {
    apiRequest.mockResolvedValue({ changed: true, pack: "clinic", from: "textiles", version: 3 });
    await apiControl("tok", { kind: "pack_fix", tenantId: T, pack: "clinic" }, reason("PACK"));
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/businesses/${T}/pack`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "customer_asked", reason_text: "The owner asked us by e-mail", confirm: "PACK", pack: "clinic" }) });
    expect(code(() => sampleControl({ kind: "pack_fix", tenantId: T, pack: "clinic" }, reason("PACK"), "support", () => null))).toBeNull();
    expect(code(() => sampleControl({ kind: "pack_fix", tenantId: T, pack: "clinic" }, reason("PACK"), "finance", () => null))).toBe("forbidden");
    expect(code(() => sampleControl({ kind: "pack_fix", tenantId: T, pack: "clinic" }, reason("pack"), "owner", () => null))).toBe("confirm_mismatch");
    const { checkRequest } = await vi.importActual<typeof import("@/app/staff/control-actions")>("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "pack_fix", tenantId: T, pack: "Clinic!" })).toBeNull();
  });

  it("the button picks one of the shop's own types and sends it", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    render(<BusinessControls c={parseControls(sampleControlsJson(T))} owner={false} support packs={PACKS} />);
    fireEvent.click(document.querySelector('[data-part="pack-fix"]') as HTMLElement);
    await screen.findByRole("dialog");
    fireEvent.change(document.querySelector('[data-part="pick"]') as HTMLElement, { target: { value: "clinic" } });
    fireEvent.click(document.querySelector('input[type="radio"][value="customer_asked"]') as HTMLElement);
    fireEvent.change(document.querySelector("textarea") as HTMLElement, { target: { value: "The owner runs a clinic, not a shop" } });
    fireEvent.change(document.querySelector('[data-part="confirm"]') as HTMLElement, { target: { value: "PACK" } });
    fireEvent.submit(document.querySelector('[data-part="control-form"]') as HTMLElement);
    await waitFor(() => expect(controlAction).toHaveBeenCalled());
    expect(controlAction.mock.calls[0]![0]).toEqual({ kind: "pack_fix", tenantId: T, pack: "clinic" });
    cleanup();
    const none = render(<BusinessControls c={parseControls(sampleControlsJson(T))} owner />);
    expect(none.container.querySelector('[data-part="pack-fix"]')).toBeNull();
  });
});

describe("P2-C: the plan new businesses start on (C1's #1623)", () => {
  it("reads the plan and the offered list; an odd id is left out; the plan now is always offered", () => {
    expect(parseSignupPlan({ plan: "early_access", offered: ["payg", "Bad!", 7] })).toEqual({ plan: "early_access", offered: ["early_access", "payg"] });
    expect(() => parseSignupPlan({ plan: null })).toThrow();
  });

  it("the staff Owner only, with PLAN; the card offers only the other plans", async () => {
    apiRequest.mockResolvedValue({ plan: "payg", from: "early_access" });
    await apiControl("tok", { kind: "signup_plan", plan: "payg" }, reason("PLAN"));
    expect(apiRequest.mock.calls[0]![0]).toBe("/v1/admin/platform/signup-plan");
    expect(code(() => sampleControl({ kind: "signup_plan", plan: "payg" }, reason("PLAN"), "support", () => null))).toBe("forbidden");
    const p = parseSignupPlan({ plan: "early_access", offered: ["early_access", "payg"] });
    const { container } = render(<SignupPlanCard p={p} owner names={{ early_access: "Early access", payg: "Pay per use" }} />);
    expect(container.querySelector('[data-part="signup-plan-now"]')).toHaveTextContent("Early access");
    fireEvent.click(container.querySelector('[data-part="signup-plan-change"]') as HTMLElement);
    await screen.findByRole("dialog");
    expect([...document.querySelectorAll('[data-part="pick"] option')].map((o) => o.textContent)).toEqual(["—", "Pay per use"]);
    cleanup();
    const ro = render(<SignupPlanCard p={p} owner={false} names={{}} />);
    expect(ro.container.querySelector('[data-part="signup-plan-change"]')).toBeNull();
  });
});
