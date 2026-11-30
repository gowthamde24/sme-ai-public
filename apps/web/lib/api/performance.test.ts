import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "./client";
import { getPerformance, parsePerformance } from "./performance";

const T = "11111111-1111-4111-8111-111111111111";
afterEach(() => vi.unstubAllGlobals());

/** C1's docs/contracts/insights.md section 2, as the contract prints it. */
const FULL = {
  days: 30,
  include_test: false,
  attempt_limit: 3,
  calls: { total: 7, answered: 3, qualified: 2, callbacks: 1, answer_rate: 0.5, qualified_rate: 0.6667 },
  never_reached: 1,
  speed_to_first_call_median_s: 100,
  avg_attempts_to_reach: 1.0,
  funnel: { received: 4, dialed: 3, answered: 2, qualified: 1, visit_booked: 1 },
  by_day: [{ day: "2026-11-27", calls: 3, answered: 2, qualified: 1 }],
};
const EMPTY = { ...FULL, calls: { total: 0, answered: 0, qualified: 0, callbacks: 0, answer_rate: null, qualified_rate: null }, never_reached: 0, speed_to_first_call_median_s: null, avg_attempts_to_reach: null, funnel: { received: 0, dialed: 0, answered: 0, qualified: 0, visit_booked: 0 }, by_day: [] };

describe("the Performance read (C1's /performance)", () => {
  it("reads every number of the contract", () => {
    expect(parsePerformance(FULL)).toEqual({
      days: 30,
      includeTest: false,
      attemptLimit: 3,
      calls: { total: 7, answered: 3, qualified: 2, callbacks: 1, answerRate: 0.5, qualifiedRate: 0.6667 },
      neverReached: 1,
      speedToFirstCallS: 100,
      avgAttemptsToReach: 1,
      funnel: { received: 4, dialed: 3, answered: 2, qualified: 1, visitBooked: 1 },
      byDay: [{ day: "2026-11-27", calls: 3, answered: 2, qualified: 1 }],
    });
  });
  it("keeps a number with nothing under it as null (never 0)", () => {
    const p = parsePerformance(EMPTY);
    expect(p.calls.answerRate).toBeNull();
    expect(p.calls.qualifiedRate).toBeNull();
    expect(p.speedToFirstCallS).toBeNull();
    expect(p.avgAttemptsToReach).toBeNull();
    expect(p.calls.total).toBe(0);
  });
  it("refuses what is not the contract's shape", () => {
    for (const body of [null, [], { ...FULL, days: 14 }, { ...FULL, calls: null }, { ...FULL, funnel: { ...FULL.funnel, received: -1 } }, { ...FULL, never_reached: "1" }, { ...FULL, calls: { ...FULL.calls, answer_rate: 1.5 } }, { ...FULL, by_day: "x" }, { ...FULL, by_day: [{ day: "27 Nov", calls: 1, answered: 0, qualified: 0 }] }, { ...FULL, attempt_limit: 0 }, { ...FULL, speed_to_first_call_median_s: "100" }]) {
      expect(() => parsePerformance(body), JSON.stringify(body).slice(0, 60)).toThrow();
    }
  });
  it("asks for the days and whether test calls count, with the person's token", async () => {
    const f = vi.fn(async () => new Response(JSON.stringify(FULL), { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", f);
    await getPerformance("tok", T, 7, true);
    expect(String((f.mock.calls[0] as unknown[])[0])).toContain(`/v1/tenants/${T}/performance?days=7&include_test=true`);
    await getPerformance("tok", T, 30, false);
    expect(String((f.mock.calls[1] as unknown[])[0])).toContain("days=30&include_test=false");
  });
  it("a route the API does not have yet is a request error the page turns into 'not available'", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ error: { code: "not_found", message: "x" } }), { status: 404, headers: { "content-type": "application/json" } })));
    await expect(getPerformance("tok", T, 30, false)).rejects.toBeInstanceOf(ApiRequestError);
  });
});
