import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/staff/control-actions", () => ({ controlAction: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/businesses/x" }));
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { PausableCard } from "@/components/v2/app/staff/PausableCard";

import { apiControl, sampleControl } from "./controls";
import { parsePausable, samplePausableJson } from "./pausable";

const T = "00000000-0000-4000-8000-000000000001";
const I = (n: number) => `8f000000-0000-4000-8000-00000000000${n}`;
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
});

describe("pause what floods (C1's PR-6)", () => {
  it("C1's rules decide where Pause shows; a staff pause is told apart; a bad row is left out, an unknown kind ignored", () => {
    const p = parsePausable({
      campaign: [{ id: I(1), status: "running" }, { id: I(2), status: "draft" }, { id: "nope", status: "running" }],
      task: [{ id: I(3), status: "approved", pause_reason: null }, { id: I(4), status: "paused", pause_reason: "staff" }],
      outreach_batch: [{ id: I(5), status: "running", paused_reason: null }, { id: I(6), status: "paused", paused_reason: "owner" }],
      outreach_rule: [{ id: I(7), active: true, paused_reason: null }, { id: I(8), active: "yes" }],
      crm_push: [{ id: I(9), type: "zoho", active: true, failing_since: "2026-12-18T22:00:00Z" }],
      something_new: [{ id: I(1) }],
    });
    expect(p.campaign!.map((x) => [x.state, x.canPause])).toEqual([["running", true], ["draft", false]]);
    expect(p.task!.map((x) => [x.canPause, x.staffPaused])).toEqual([[true, false], [false, true]]);
    expect(p.outreach_batch!.map((x) => x.canPause)).toEqual([true, false]);
    expect(p.outreach_rule!.map((x) => x.state)).toEqual(["on"]);
    expect(p.crm_push![0]).toMatchObject({ state: "on", canPause: true, failing: true, type: "zoho" });
    expect(Object.keys(p)).not.toContain("something_new");
  });

  it("sends the API's own body", async () => {
    apiRequest.mockResolvedValue({});
    await apiControl("tok", { kind: "staff_pause", tenantId: T, what: "outreach_batch", id: I(5) }, { code: "incident", text: "It is calling every minute" });
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/businesses/${T}/pause`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "incident", reason_text: "It is calling every minute", kind: "outreach_batch", id: I(5) }) });
  });

  it("owner and support pause; finance and viewer cannot; the server action takes only a known kind", async () => {
    const r = { kind: "staff_pause", tenantId: T, what: "webhook", id: I(1) } as const;
    const reason = { code: "incident", text: "It is failing again and again" };
    expect(() => sampleControl(r, reason, "support", () => null)).not.toThrow();
    expect(() => sampleControl(r, reason, "finance", () => null)).toThrow();
    const { checkRequest } = await vi.importActual<typeof import("@/app/staff/control-actions")>("@/app/staff/control-actions");
    expect(await checkRequest({ kind: "staff_pause", tenantId: T, what: "webhook", id: I(1) })).toEqual(r);
    expect(await checkRequest({ kind: "staff_pause", tenantId: T, what: "assistant", id: I(1) })).toBeNull();
  });

  it("the card: Pause only on what may be paused, and only for the staff Owner or Support", () => {
    const p = parsePausable(samplePausableJson());
    const { container } = render(<PausableCard p={p} tenantId={T} can />);
    // the sample: an active source (yes), a paused one (no), an active sheet (yes), a failing webhook (yes), a running list (yes), a rule paused by our support (no)
    expect(container.querySelectorAll('[data-part="staff-pause"]')).toHaveLength(4);
    expect(container.querySelector('[data-part="pausable-outreach_rule"]')).toHaveTextContent("paused by our support");
    expect(container.querySelector('[data-part="pausable-webhook"]')).toHaveTextContent("failing since");
    cleanup();
    const ro = render(<PausableCard p={p} tenantId={T} can={false} />);
    expect(ro.container.querySelectorAll('[data-part="staff-pause"]')).toHaveLength(0);
  });
});
