import { ApiAuthError, ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bool, int, optInt, readRows, rec, uuid } from "./shape";

/**
 * What each AI employee's answered incoming calls came to (docs/contracts/employees.md, "Results"; `GET /employees/results`): counts of stored calls today, in 7 and in 30 India days. SERVER ONLY.
 * A call with no employee noted belongs to the main assistant. `notAnswered` null = not known to this reader (never 0); `averageSeconds` null = no call with a length.
 */
export const PERIODS = ["today", "days_7", "days_30"] as const;
export type Period = (typeof PERIODS)[number];
export type ResultNumbers = { callsAnswered: number; visitsBooked: number; callBacks: number; notAnswered: number | null; averageSeconds: number | null };
export type EmployeeResults = Readonly<Record<Period, ResultNumbers>>;
/** By the employee's id. */
export type TeamResults = Readonly<Record<string, EmployeeResults>>;

const numbers = (v: unknown): ResultNumbers => {
  const r = rec(v, "results of a period");
  return {
    callsAnswered: int(r.calls_answered, "calls_answered"),
    visitsBooked: int(r.visits_booked, "visits_booked"),
    callBacks: int(r.call_backs, "call_backs"),
    notAnswered: optInt(r.not_answered, "not_answered"),
    averageSeconds: optInt(r.average_seconds, "average_seconds"),
  };
};
export function parseResults(json: unknown): TeamResults {
  const rows = readRows(rec(json, "employee results").employees, "employees", (row) => {
    const r = rec(row, "employee result");
    bool(r.is_default, "is_default");
    return [uuid(r.employee_id, "employee_id"), { today: numbers(r.today), days_7: numbers(r.days_7), days_30: numbers(r.days_30) }] as const;
  });
  return Object.fromEntries(rows);
}

/** For a page: null = this API does not have it (404, or 422 from an API that reads "results" as an employee's id), "unread" = it could not be read now. Only a lost session is passed on. */
export async function readEmployeeResults(token: string, tenantId: string): Promise<TeamResults | "unread" | null> {
  if (!isCanonicalUuid(tenantId)) return null;
  try {
    return parseResults(await apiRequest(`/v1/tenants/${tenantId}/employees/results`, token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof ApiRequestError && (error.status === 404 || error.status === 422)) return null;
    if (error instanceof ApiContractError) console.error("employee results:", error.message);
    return "unread";
  }
}
