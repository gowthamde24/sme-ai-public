import { afterEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiRequestError } from "@/lib/api/client";

import { parsePlan, parsePlanned, readPlan, setRenewal, setStockAlert } from "./renewal";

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
    // the API's own code for a missing second factor is mfa_required (errors.mfa_required); step_up_required is the older name: both mean "enter your code"
    request.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await setRenewal("tok", T, ID, false)).toEqual({ ok: false, error: "step_up" });
    request.mockRejectedValueOnce(new ApiRequestError(409, "numbers_unavailable", "x", "held"));
    expect(await setRenewal("tok", T, ID, false)).toEqual({ ok: false, error: "held" });
    request.mockResolvedValueOnce({ type: "mobile", enabled: true });
    expect(await setStockAlert("tok", T, true)).toBe(true);
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/numbers/stock-alert`, "tok", { method: "PUT", body: JSON.stringify({ type: "mobile", enabled: true }) });
  });
});

describe("the renewal states and Renew now (C1's docs/contracts/number-renewal.md, 31 Dec 2026)", () => {
  it("reads state, paid_until and release_on; a state we do not know (today's call words) is null, never a failure", async () => {
    const { parsePlanned } = await import("./renewal");
    const ok = parsePlanned({ ...ROW, rent_state: "held", lifecycle: "held", paid_until: "2027-01-14", release_on: "2027-01-31" });
    expect(ok).toMatchObject({ lifecycle: "held", state: "held", paidUntil: "2027-01-14", releaseOn: "2027-01-31" });
    expect(parsePlanned({ ...ROW, state: "calls_on" })).toMatchObject({ state: null, paidUntil: null, releaseOn: null }); // (`state` keeps today's call words: never read as the renewal state)
    expect(parsePlanned({ ...ROW, state: "held" })?.state).toBeNull();
    expect(parsePlanned({ ...ROW, rent_state: "due_soon", paid_until: "soon" })).toMatchObject({ state: "due_soon", paidUntil: null });
  });
  it("renew now: POST .../renew-now; credits short, a held or released number and the second factor are said; off or unset asks nothing", async () => {
    const { renewNow } = await import("./renewal");
    vi.stubEnv("NUMBER_RENEWAL", "1");
    vi.stubEnv("NUMBER_RENEW_NOW", "");
    expect(await renewNow("tok", T, ID)).toEqual({ ok: false, error: "down" });
    expect(request).not.toHaveBeenCalled();
    vi.stubEnv("NUMBER_RENEW_NOW", "1");
    request.mockResolvedValueOnce({ ...ROW, lifecycle: "active", rent_state: "active", paid_until: "2027-02-14" });
    const done = await renewNow("tok", T, ID);
    expect(done.ok && done.number.paidUntil).toBe("2027-02-14");
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/numbers/${ID}/renew-now`, "tok", { method: "POST", body: "{}" });
    request.mockRejectedValueOnce(new ApiRequestError(402, "credits_needed", "x", "credits_short"));
    expect(await renewNow("tok", T, ID)).toEqual({ ok: false, error: "credits" });
    request.mockRejectedValueOnce(new ApiRequestError(409, "renewal_refused", "x", "released"));
    expect(await renewNow("tok", T, ID)).toEqual({ ok: false, error: "released" });
    request.mockRejectedValueOnce(new ApiRequestError(409, "renewal_refused", "x", "no_rent"));
    expect(await renewNow("tok", T, ID)).toEqual({ ok: false, error: "no_rent" }); // (not "already released")
    request.mockRejectedValueOnce(new ApiRequestError(409, "renewal_refused", "x", "held"));
    expect(await renewNow("tok", T, ID)).toEqual({ ok: false, error: "down" }); // (renew now makes a held number active: it is never refused for being held)
    request.mockRejectedValueOnce(new ApiRequestError(403, "step_up_required", "x"));
    expect(await renewNow("tok", T, ID)).toEqual({ ok: false, error: "step_up" });
    request.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await renewNow("tok", T, ID)).toEqual({ ok: false, error: "step_up" });
    vi.unstubAllEnvs();
  });
});

describe("what the API sends for a number (31 Dec 2026)", () => {
  it("a stopped renewal reads as stopped, never as renewing; a price comes from rent_paise when there is no rent_text", async () => {
    const { parsePlanned } = await import("./renewal");
    expect(parsePlanned({ ...ROW, renewal: "stopped" })?.renewal).toBe("off");
    expect(parsePlanned({ ...ROW, renewal: "on" })?.renewal).toBe("on");
    const { rent_text: _drop, ...noText } = ROW as Record<string, unknown>;
    void _drop;
    expect(parsePlanned({ ...noText, rent_paise: 49900 })?.rentText).toBe("₹499");
    expect(parsePlanned({ ...noText })?.rentText).toBe("");
  });
  it("stop and keep: no rent is said as no rent (not 'already released')", async () => {
    vi.stubEnv("NUMBER_RENEWAL", "1");
    request.mockRejectedValueOnce(new ApiRequestError(409, "renewal_refused", "x", "no_rent"));
    expect(await setRenewal("tok", T, ID, false)).toEqual({ ok: false, error: "no_rent" });
    vi.unstubAllEnvs();
  });
});

describe("C1's real contract (docs/contracts/number-renewal.md, c1/renewal be2a123f; 31 Dec 2026)", () => {
  // exactly what services/ai-api app/numbers/service.renewal_plan adds to a NumberOut row of GET /numbers: the key is `rent_state` (never `state`), `paid_until` is a moment, `rent_text` has " a month"
  const LIST_ROW = { id: ID, number: "+914071234567", display: "040 7123 4567", type: "landline", state: "calls_on", monthly_price_paise: 49900, paid_until: "2027-01-14T18:30:00+00:00", renews: true, lifecycle: "held", renewal: "on", renews_on: null, rent_text: "₹499 a month", rent_state: "held", release_on: "2027-01-31" };
  it("the list row: rent_state (not state), release_on, paid_until as a moment read as the India day, the price without ' a month'", () => {
    const n = parsePlanned(LIST_ROW);
    expect(n).toMatchObject({ lifecycle: "held", state: "held", releaseOn: "2027-01-31", rentText: "₹499", paidUntil: "2027-01-15" }); // 18:30 UTC is already 15 January in India
    expect(parsePlanned({ ...LIST_ROW, state: "held", rent_state: undefined })?.state).toBeNull(); // `state` is the number's calls: never read as the renewal state
    for (const s of ["active", "due_soon", "grace", "held", "released"]) expect(parsePlanned({ ...LIST_ROW, rent_state: s })?.state, s).toBe(s);
    expect(parsePlanned({ ...LIST_ROW, rent_state: "paid" })?.state).toBeNull();
  });
  it("the answer of POST renewal and renew-now (PlannedOut): rent_paise, rent_text, paid_until as a moment, rent_state, release_on", () => {
    const ans = { id: ID, number: "+914071234567", type: "landline", lifecycle: "ending", renewal: "off", renews_on: null, ends_on: "2027-01-14", rent_paise: 49900, rent_text: "₹499 a month", paid_until: "2027-01-14T04:00:00Z", rent_state: "due_soon", release_on: "2027-01-14" };
    expect(parsePlanned(ans)).toMatchObject({ lifecycle: "ending", renewal: "off", endsOn: "2027-01-14", rentText: "₹499", paidUntil: "2027-01-14", state: "due_soon", releaseOn: "2027-01-14" });
    expect(parsePlanned({ ...ans, rent_paise: 29950, rent_text: "₹299.50 a month" })?.rentText).toBe("₹299.50");
    expect(parsePlanned({ ...ans, rent_paise: undefined, rent_text: "₹499 a month" })?.rentText).toBe("₹499");
    expect(parsePlanned({ ...ans, paid_until: "tomorrow" })?.paidUntil).toBeNull();
  });
  it("a list without a rent row reads as no renewal card (no lifecycle), and the page's limit/stock keys still parse", () => {
    expect(parsePlanned({ id: ID, number: "+914071234567", display: "x", type: "mobile", state: "calls_on" })).toBeNull();
    expect(parsePlan({ numbers: [LIST_ROW], limit: { max_numbers: 5, count: 1, can_add: true, reason: null }, stock_alerts: { mobile: false }, next_rent_paise: 49900, next_rent_due_on: "2027-01-15", rent_shortfall_paise: 0, rent_overdue: false })).toMatchObject({ canAdd: true, max: 5 });
  });
});
