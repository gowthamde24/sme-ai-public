import { ApiAuthError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * Jobs: this week (C1's docs/contracts/jobs-week.md, 25 Nov 2026): `GET /v1/tenants/{t}/jobs/week`, every member, 404 while JOBS is off. One call for all jobs, beside `GET /jobs`: it carries the two numbers a row may show ("last week 12 calls, 3 visits").
 * `null` = this job has no such thing: nothing is shown for it (never 0). `cost` is always null for now and is not read: money is metered for the whole month. A failure here is "no numbers": the Jobs list still draws.
 */
export type JobWeek = { calls: number | null; visits: number | null };
const count = (v: unknown): number | null => (typeof v === "number" && Number.isSafeInteger(v) && v >= 0 && v <= 1_000_000 ? v : null);

export function parseJobsWeek(json: unknown): Map<string, JobWeek> {
  const out = new Map<string, JobWeek>();
  const items = typeof json === "object" && json !== null && !Array.isArray(json) ? (json as Record<string, unknown>).items : null;
  if (!Array.isArray(items)) return out;
  for (const raw of items.slice(0, 200)) {
    if (typeof raw !== "object" || raw === null) continue;
    const r = raw as Record<string, unknown>;
    if (typeof r.id !== "string" || !isCanonicalUuid(r.id)) continue;
    const week = { calls: count(r.calls), visits: count(r.visits) };
    if (week.calls !== null || week.visits !== null) out.set(r.id, week);
  }
  return out;
}
export async function readJobsWeek(token: string, tenantId: string): Promise<Map<string, JobWeek>> {
  if (!isCanonicalUuid(tenantId)) return new Map();
  try {
    return parseJobsWeek(await apiRequest(`/v1/tenants/${tenantId}/jobs/week`, token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return new Map();
  }
}
