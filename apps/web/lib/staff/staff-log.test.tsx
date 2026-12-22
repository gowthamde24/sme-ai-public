import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/staff/control-actions", () => ({ controlAction: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/team" }));
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { TeamList } from "@/components/v2/app/staff/TeamList";

import { NO_FILTER, filterOf, filterParams } from "./audit-filter";
import { SAMPLE_STAFF_JSON, apiControl, parseStaff, sampleControl } from "./controls";
import { apiAudit } from "./ops";

const S2 = "00000000-0000-4000-8000-00000000a002";
const reason = (confirm?: string) => ({ code: "customer_asked", text: "Moving to the money desk", ...(confirm !== undefined ? { confirm } : {}) });
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
});

describe("staff log filters and staff roles (C1's PR-11)", () => {
  it("the filters from the address: closed words only, real days, from after to dropped, a known kind", () => {
    expect(filterOf({ action: ["refund", "Refund!", "refund"], from: "2026-12-01", to: "2026-12-19", kind: "invoice" })).toEqual({ actions: ["refund"], from: "2026-12-01", to: "2026-12-19", targetKind: "invoice" });
    expect(filterOf({ from: "2026-12-20", to: "2026-12-01" })).toEqual(NO_FILTER);
    expect(filterOf({ from: "2026-02-30", kind: "everything" })).toEqual(NO_FILTER);
  });

  it("the API is sent a filter key only when it is used", async () => {
    apiRequest.mockResolvedValue({ items: [], next_cursor: null });
    await apiAudit("tok", { tenantId: null, staffId: null, cursor: null });
    expect(apiRequest.mock.calls[0]![0]).toBe("/v1/admin/audit?limit=50");
    await apiAudit("tok", { tenantId: null, staffId: null, cursor: null, filter: { actions: ["refund", "credit"], from: "2026-12-01", to: null, targetKind: "invoice" } });
    expect(apiRequest.mock.calls[1]![0]).toBe("/v1/admin/audit?limit=50&action=refund&action=credit&from=2026-12-01&target_kind=invoice");
    expect(filterParams(NO_FILTER)).toEqual([]);
  });

  it("a role change goes to the API with the name typed; the sample refuses the owner, the same role and a wrong name", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "staff_role", staffId: S2, role: "finance" }, reason("Anu S."));
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/staff/${S2}/role`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "customer_asked", reason_text: "Moving to the money desk", confirm: "Anu S.", role: "finance" }) });
    const code = (run: () => unknown) => {
      try {
        run();
        return null;
      } catch (e) {
        return (e as { code?: string }).code;
      }
    };
    expect(code(() => sampleControl({ kind: "staff_role", staffId: S2, role: "finance" }, reason("Anu S."), "owner", () => null))).toBeNull();
    expect(code(() => sampleControl({ kind: "staff_role", staffId: S2, role: "support" }, reason("Anu S."), "owner", () => null))).toBe("already");
    expect(code(() => sampleControl({ kind: "staff_role", staffId: S2, role: "finance" }, reason("Anu"), "owner", () => null))).toBe("confirm_mismatch");
    expect(code(() => sampleControl({ kind: "staff_role", staffId: "00000000-0000-4000-8000-00000000a001", role: "viewer" }, reason("Gowtham"), "owner", () => null))).toBe("last_owner");
    expect(code(() => sampleControl({ kind: "staff_role", staffId: S2, role: "finance" }, reason("Anu S."), "support", () => null))).toBe("forbidden");
    const { checkRequest } = await vi.importActual<typeof import("@/app/staff/control-actions")>("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "staff_role", staffId: S2, role: "owner" })).toBeNull();
  });

  it("the Team page: Change role for everyone but the owner and yourself", () => {
    const staff = parseStaff(SAMPLE_STAFF_JSON);
    const { container } = render(<TeamList staff={staff} meId="00000000-0000-4000-8000-00000000a003" />);
    const rows = [...container.querySelectorAll("li[data-id]")].map((li) => [li.getAttribute("data-id")!.slice(-4), li.querySelector('[data-part="role-change"]') !== null]);
    expect(rows).toEqual([["a001", false], ["a002", true], ["a003", false]]);
  });
});
