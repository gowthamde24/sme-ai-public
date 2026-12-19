import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/businesses/x" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { BusinessControls } from "@/components/v2/app/staff/BusinessControls";

import { apiControl, parseControls, sampleControl, sampleControlsJson } from "./controls";

const T = "00000000-0000-4000-8000-000000000001";
const OWNER = "5a5a5a5a-0000-4000-8000-000000000001";
const STAFF = "6b6b6b6b-0000-4000-8000-000000000001";
const D = "7d0c1a2b-0000-4000-8000-000000000021";
const reason = (confirm?: string, text = "The owner asked us by e-mail") => ({ code: "customer_asked", text, ...(confirm !== undefined ? { confirm } : {}) });
const errOf = (run: () => unknown) => {
  try {
    run();
    return null;
  } catch (e) {
    return (e as { code?: string }).code ?? "thrown";
  }
};
const named = () => "Sample business";
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
  controlAction.mockReset();
});

describe("account requests (C1's PR-8)", () => {
  it("sends the API's own routes; the owner change carries its two confirmations in their own keys", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "plan_cancel", tenantId: T }, reason("CANCEL"));
    await apiControl("tok", { kind: "deletion_cancel", tenantId: T, requestId: D }, reason("Sample business"));
    await apiControl("tok", { kind: "member_remove", tenantId: T, userId: STAFF }, reason("co•••@gmail.com"));
    await apiControl("tok", { kind: "owner_change", tenantId: T, newOwner: STAFF, oldOwner: OWNER, removeOld: false, confirmWord: "OWNER" }, reason("Sample business", "Verified in ticket T-1234 with the papers"));
    const paths = apiRequest.mock.calls.map((c) => c[0]);
    expect(paths).toEqual([`/v1/admin/businesses/${T}/plan/cancel`, `/v1/admin/businesses/${T}/deletion/${D}/cancel`, `/v1/admin/businesses/${T}/people/${STAFF}/remove`, `/v1/admin/businesses/${T}/owner`]);
    expect(JSON.parse(apiRequest.mock.calls[0]![2].body)).toEqual({ reason_code: "customer_asked", reason_text: "The owner asked us by e-mail", confirm: "CANCEL" });
    expect(JSON.parse(apiRequest.mock.calls[3]![2].body)).toEqual({ reason_code: "customer_asked", reason_text: "Verified in ticket T-1234 with the papers", new_owner: STAFF, old_owner: OWNER, remove_old: false, confirm_name: "Sample business", confirm_word: "OWNER" });
  });

  it("the sample refuses what the database refuses", () => {
    const plan = { kind: "plan_cancel", tenantId: T } as const;
    expect(errOf(() => sampleControl(plan, reason("CANCEL"), "finance", named))).toBeNull();
    expect(errOf(() => sampleControl(plan, reason("CANCEL"), "support", named))).toBe("forbidden");
    expect(errOf(() => sampleControl(plan, reason("cancel"), "owner", named))).toBe("confirm_mismatch");
    const remove = { kind: "member_remove", tenantId: T, userId: STAFF } as const;
    expect(errOf(() => sampleControl(remove, reason("x"), "finance", named))).toBe("forbidden");
    const change = (confirmWord: string) => ({ kind: "owner_change", tenantId: T, newOwner: STAFF, oldOwner: OWNER, removeOld: true, confirmWord }) as const;
    expect(errOf(() => sampleControl(change("OWNER"), reason("Sample business", "too short"), "owner", named))).toBe("reason_required");
    expect(errOf(() => sampleControl(change("owner"), reason("Sample business", "Verified in ticket T-1234 with the papers"), "owner", named))).toBe("confirm_mismatch");
    expect(errOf(() => sampleControl(change("OWNER"), reason("Sample business", "Verified in ticket T-1234 with the papers"), "owner", named))).toBeNull();
  });

  it("the server action takes only what the screen could have made", async () => {
    const { checkRequest } = await vi.importActual<typeof import("@/app/staff/control-actions")>("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "owner_change", tenantId: T, newOwner: OWNER, oldOwner: OWNER, removeOld: false, confirmWord: "OWNER" })).toBeNull();
    expect(await checkRequest({ kind: "owner_change", tenantId: T, newOwner: STAFF, oldOwner: OWNER, removeOld: "yes", confirmWord: "OWNER" })).toBeNull();
    expect(await checkRequest({ kind: "deletion_cancel", tenantId: T, requestId: D })).toEqual({ kind: "deletion_cancel", tenantId: T, requestId: D });
  });

  it("the buttons: Cancel plan for owner and finance; remove and hand-over for the owner only, never removing an owner", () => {
    const c = parseControls(sampleControlsJson(T));
    const parts = (owner: boolean, finance: boolean) => {
      const { container } = render(<BusinessControls c={c} owner={owner} finance={finance} />);
      const n = (p: string) => container.querySelectorAll(`[data-part="${p}"]`).length;
      const got = { plan: n("plan-cancel"), remove: n("member-remove"), change: n("owner-change") };
      cleanup();
      return got;
    };
    expect(parts(true, false)).toEqual({ plan: 1, remove: 1, change: 1 });
    expect(parts(false, true)).toEqual({ plan: 1, remove: 0, change: 0 });
    expect(parts(false, false)).toEqual({ plan: 0, remove: 0, change: 0 });
  });

  it("the hand-over dialog asks for the new owner, the business's name and OWNER, and sends them", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null } });
    const c = parseControls(sampleControlsJson(T));
    render(<BusinessControls c={c} owner />);
    fireEvent.click(document.querySelector('[data-part="owner-change"]') as HTMLElement);
    await screen.findByRole("dialog");
    fireEvent.change(document.querySelector('[data-part="owner-new"]') as HTMLElement, { target: { value: STAFF } });
    fireEvent.click(document.querySelector('input[type="radio"][value="customer_asked"]') as HTMLElement);
    fireEvent.change(document.querySelector("textarea") as HTMLElement, { target: { value: "Verified in ticket T-1234 with the papers" } });
    fireEvent.change(document.querySelector('[data-part="confirm"]') as HTMLElement, { target: { value: "Sample business" } });
    fireEvent.change(document.querySelector('[data-part="owner-word"]') as HTMLElement, { target: { value: "OWNER" } });
    fireEvent.submit(document.querySelector('[data-part="control-form"]') as HTMLElement);
    await waitFor(() => expect(controlAction).toHaveBeenCalled());
    expect(controlAction.mock.calls[0]).toEqual([{ kind: "owner_change", tenantId: T, oldOwner: OWNER, newOwner: STAFF, removeOld: false, confirmWord: "OWNER" }, "customer_asked", "Verified in ticket T-1234 with the papers", "Sample business"]);
  });
});
