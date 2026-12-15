import { afterEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiRequestError } from "./client";
import { approveVisit, parseSupportAccess, readSupportAccess, setRequireOk } from "./support-access";

const T = "22222222-2222-4222-8222-222222222222";
afterEach(() => request.mockReset());

describe("Require my OK before support views my account (C1's /support-access)", () => {
  it("reads require_ok and approved_until; an odd answer is null", () => {
    expect(parseSupportAccess({ require_ok: true, approved_until: "2026-12-15T19:00:00Z" })).toEqual({ requireOk: true, approvedUntil: "2026-12-15T19:00:00Z" });
    expect(parseSupportAccess({ require_ok: false, approved_until: null })).toEqual({ requireOk: false, approvedUntil: null });
    expect(parseSupportAccess({})).toBeNull();
  });
  it("GET, PUT {require_ok}, POST /approve; the second factor is said; a failed read is null", async () => {
    request.mockResolvedValueOnce({ require_ok: false, approved_until: null });
    expect(await readSupportAccess("tok", T)).toEqual({ requireOk: false, approvedUntil: null });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/support-access`, "tok");
    request.mockResolvedValueOnce({ require_ok: true, approved_until: null });
    expect(await setRequireOk("tok", T, true)).toEqual({ ok: true, access: { requireOk: true, approvedUntil: null } });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/support-access`, "tok", { method: "PUT", body: JSON.stringify({ require_ok: true }) });
    request.mockRejectedValueOnce(new ApiRequestError(403, "step_up_required", "x"));
    expect(await approveVisit("tok", T)).toEqual({ ok: false, error: "step_up" });
    request.mockResolvedValueOnce({ require_ok: true, approved_until: "2026-12-15T19:00:00Z" });
    expect(await approveVisit("tok", T)).toMatchObject({ ok: true, access: { approvedUntil: "2026-12-15T19:00:00Z" } });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/support-access/approve`, "tok", { method: "POST", body: "{}" });
    request.mockRejectedValueOnce(new ApiRequestError(503, "api_unreachable", "x"));
    expect(await readSupportAccess("tok", T)).toBeNull();
  });
});
