import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad, int, isRec, list, oneOf, rec, str } from "./shape";

/**
 * Performance (IA step 1, C1's docs/contracts/insights.md section 2; 404 until the API has it): `GET /v1/tenants/{t}/performance?days=7|30|90&include_test=false` (Owner, Admin, Sales). SERVER ONLY, with the person's own token.
 * A number with nothing under it is null (a rate with no calls, a median with nothing dialed, attempts with nobody reached): never turned into 0 and never made up, the screen shows "-". Test calls are left out unless `include_test=true`
 * (a staging demo has only test calls).
 */
export const PERFORMANCE_DAYS = [7, 30, 90] as const;
export type PerformanceDays = (typeof PERFORMANCE_DAYS)[number];
export type Funnel = { received: number; dialed: number; answered: number; qualified: number; visitBooked: number };
export type PerformanceDay = { day: string; calls: number; answered: number; qualified: number };
export type Performance = {
  days: PerformanceDays;
  includeTest: boolean;
  attemptLimit: number;
  calls: { total: number; answered: number; qualified: number; callbacks: number; answerRate: number | null; qualifiedRate: number | null };
  neverReached: number;
  speedToFirstCallS: number | null;
  avgAttemptsToReach: number | null;
  funnel: Funnel;
  byDay: PerformanceDay[];
};

const COUNT_MAX = 100_000_000;
const count = (v: unknown, what: string): number => int(v, what, 0, COUNT_MAX);
/** A rate between 0 and 1, or null. */
function rate(v: unknown, what: string): number | null {
  if (v === null || v === undefined) return null;
  return typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= 1 ? v : bad(what);
}
function nonNegative(v: unknown, what: string): number | null {
  if (v === null || v === undefined) return null;
  return typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= 1e9 ? v : bad(what);
}

export function parsePerformance(json: unknown): Performance {
  const x = rec(json, "performance");
  const days = x.days;
  if (!(PERFORMANCE_DAYS as readonly unknown[]).includes(days)) bad("days");
  const c = rec(x.calls, "calls");
  const f = rec(x.funnel, "funnel");
  return {
    days: days as PerformanceDays,
    includeTest: x.include_test === true,
    attemptLimit: int(x.attempt_limit, "attempt_limit", 1, 100),
    calls: { total: count(c.total, "total"), answered: count(c.answered, "answered"), qualified: count(c.qualified, "qualified"), callbacks: count(c.callbacks, "callbacks"), answerRate: rate(c.answer_rate, "answer_rate"), qualifiedRate: rate(c.qualified_rate, "qualified_rate") },
    neverReached: count(x.never_reached, "never_reached"),
    speedToFirstCallS: nonNegative(x.speed_to_first_call_median_s, "speed_to_first_call_median_s"),
    avgAttemptsToReach: nonNegative(x.avg_attempts_to_reach, "avg_attempts_to_reach"),
    funnel: { received: count(f.received, "received"), dialed: count(f.dialed, "dialed"), answered: count(f.answered, "funnel answered"), qualified: count(f.qualified, "funnel qualified"), visitBooked: count(f.visit_booked, "visit_booked") },
    byDay: list(x.by_day, "by_day", 100).map((row) => {
      if (!isRec(row)) return bad("by_day row");
      const day = str(row.day, "day", 10);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) bad("day");
      return { day, calls: count(row.calls, "day calls"), answered: count(row.answered, "day answered"), qualified: count(row.qualified, "day qualified") };
    }),
  };
}

const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/performance`;
};
export async function getPerformance(token: string, tenantId: string, days: PerformanceDays, includeTest: boolean): Promise<Performance> {
  oneOf(String(days), ["7", "30", "90"], "days");
  return parsePerformance(await apiRequest(`${base(tenantId)}?days=${days}&include_test=${includeTest ? "true" : "false"}`, token));
}
