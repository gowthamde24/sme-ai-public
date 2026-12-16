import { afterEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiRequestError } from "@/lib/api/client";

import { parsePlan, readPlan, setRenewal, setStockAlert } from "./renewal";

const T = "22222222-2222-4222-8222-222222222222";
const ID = "33333333-3333-4333-8333-333333333333";
const ROW = { id: ID, number: "+914071234567", display: "x", type: "landline", state: "calls_on", lifecycle: "active", renewal: "on", renews_on: "2027-01-15", ends_on: null, rent_text: "₹499", rent_state: "ok" };
const ANSWER = { numbers: [ROW], limit: { max_numbers: 2, count: 1, can_add: false, reason: "already_has_number" }, stock_alerts: { mobile: true } };

describe("renewing numbers (C1's Release D contract)", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    request.mockReset();
  });
  it("reads lifecycle (not state), the renewal dates, the limit and the stock alert; an older answer (no limit) is null", () => {
    const p = parsePlan(ANSWER)!;
    expect(p.numbers[0]).toMatchObject({ id: ID, display: "+91 40712 34567", lifecycle: "active", renewal: "on", renewsOn: "2027-01-15", endsOn: null, rentText: "₹499" });
    expect(p).toMatchObject({ canAdd: false, addReason: "already_has_number", max: 2, stockAlertMobile: true });
    expect(parsePlan({ numbers: [ROW] })).toBeNull();
    expect(parsePlan({ ...ANSWER, numbers: [{ ...ROW, lifecycle: "weird" }] })!.numbers).toEqual([]);
  });
  it("off: nothing is asked; 1: the numbers GET; stop and keep go to POST .../renewal; a held or released number and the second factor are said", async () => {
    expect(await readPlan("tok", T)).toBeNull();
    expect(request).not.toHaveBeenCalled();
    vi.stubEnv("NUMBER_RENEWAL", "1");
    request.mockResolvedValueOnce(ANSWER);
    expect((await readPlan("tok", T))?.numbers).toHaveLength(1);
    request.mockResolvedValueOnce({ ...ROW, lifecycle: "ending", renewal: "off", renews_on: null, ends_on: "2027-01-14" });
    expect(await setRenewal("tok", T, ID, false)).toMatchObject({ ok: true, number: { lifecycle: "ending", endsOn: "2027-01-14" } });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/numbers/${ID}/renewal`, "tok", { method: "POST", body: JSON.stringify({ renew: false }) });
    request.mockRejectedValueOnce(new ApiRequestError(403, "step_up_required", "x"));
    expect(await setRenewal("tok", T, ID, false)).toEqual({ ok: false, error: "step_up" });
    request.mockRejectedValueOnce(new ApiRequestError(409, "numbers_unavailable", "x", "held"));
    expect(await setRenewal("tok", T, ID, false)).toEqual({ ok: false, error: "held" });
    request.mockResolvedValueOnce({ type: "mobile", enabled: true });
    expect(await setStockAlert("tok", T, true)).toBe(true);
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/numbers/stock-alert`, "tok", { method: "PUT", body: JSON.stringify({ type: "mobile", enabled: true }) });
  });
});
