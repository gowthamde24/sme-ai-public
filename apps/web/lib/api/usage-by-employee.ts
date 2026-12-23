import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad, bool, int, isRec, list, oneOf, optInt, optIso, optStr, rec, str, uuid, word } from "./shape";

/**
 * What each AI employee cost (IA step 1, C1's docs/contracts/insights.md section 3; 404 until the API has it): `GET /v1/tenants/{t}/billing/usage-by-employee?days=7|30|90` (Owner, Admin). SERVER ONLY, with the person's own token.
 * Money is whole paise with a `_text` beside it ("₹5.50", shown as sent). `avg_*` and `share` are null with nothing under them; `runway_days` and `runway_text` are null when nothing was spent in the last 14 days (the screen then says "no spending yet", never a number).
 */
export const USAGE_DAYS = [7, 30, 90] as const;
export type UsageDays = (typeof USAGE_DAYS)[number];
export type EmployeeUsage = { employeeId: string; name: string; role: string; isDefault: boolean; status: string; spentPaise: number; spentText: string; calls: number; minutes: number; avgPaisePerCall: number | null; avgPerCallText: string | null; avgCallSeconds: number | null; share: number | null };
export type SearchUsage = { spentPaise: number; spentText: string; searches: number; share: number | null };
/** C1's #1709 (app audit item 10): the period's money that is neither a call nor a search (mostly the phone number's rent), so the rows add up to the total: the API's own label, amount text and share. */
export type RentUsage = { label: string; spentPaise: number; spentText: string; share: number | null };
export type TopUp = { at: string; amountPaise: number; amountText: string };
export type UsageByEmployee = {
  days: UsageDays;
  totalSpentPaise: number;
  totalSpentText: string;
  employees: EmployeeUsage[];
  searches: SearchUsage;
  balancePaise: number;
  balanceText: string;
  dailySpendPaise: number | null;
  runwayDays: number | null;
  runwayText: string | null;
  spent24hPaise: number;
  spent24hText: string;
  calls30d: number;
  lastTopUp: TopUp | null;
  /** absent = no rent row (the API has none for the period, or an older API, or a value of another shape: never guessed) */
  rent?: RentUsage;
  /** the API counted the calls themselves, not the charges (`calls_from: "calls"`, a shop whose calls are free; 23 Dec 2026); absent = charged calls only, so for a free shop nothing may be said about its calls */
  realCalls?: true;
};

const PAISE_MAX = 100_000_000_000;
const paise = (v: unknown, what: string): number => int(v, what, 0, PAISE_MAX);
const text = (v: unknown, what: string): string => str(v, what, 40);
const optText = (v: unknown, what: string): string | null => optStr(v, what, 40);
function share(v: unknown, what: string): number | null {
  if (v === null || v === undefined) return null;
  return typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= 1.0001 ? v : bad(what);
}
function minutes(v: unknown): number {
  return typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= 100_000_000 ? v : bad("minutes");
}

/** Read tolerantly: a rent part that is missing, null or odd is no row, never a page that fails to load. */
function parseRent(v: unknown): RentUsage | null {
  if (!isRec(v)) return null;
  const okText = (x: unknown, max: number): x is string => typeof x === "string" && x.trim().length > 0 && x.length <= max;
  if (!okText(v.label, 60) || !okText(v.spent_text, 40)) return null;
  if (typeof v.spent_paise !== "number" || !Number.isSafeInteger(v.spent_paise) || v.spent_paise < 0 || v.spent_paise > PAISE_MAX) return null;
  const sh = v.share === null || v.share === undefined ? null : typeof v.share === "number" && Number.isFinite(v.share) && v.share >= 0 && v.share <= 1.0001 ? v.share : undefined;
  if (sh === undefined) return null;
  return { label: v.label, spentPaise: v.spent_paise, spentText: v.spent_text, share: sh };
}

export function parseUsageByEmployee(json: unknown): UsageByEmployee {
  const x = rec(json, "usage");
  if (!(USAGE_DAYS as readonly unknown[]).includes(x.days)) bad("days");
  const s = rec(x.searches, "searches");
  const rent = parseRent(x.rent);
  const last = x.last_top_up === null || x.last_top_up === undefined ? null : rec(x.last_top_up, "last_top_up");
  return {
    days: x.days as UsageDays,
    totalSpentPaise: paise(x.total_spent_paise, "total_spent_paise"),
    totalSpentText: text(x.total_spent_text, "total_spent_text"),
    employees: list(x.employees, "employees", 200).map((row) => {
      if (!isRec(row)) return bad("employee row");
      return {
        employeeId: uuid(row.employee_id, "employee_id"),
        name: str(row.name, "name", 60),
        role: word(row.role, "role"),
        isDefault: bool(row.is_default, "is_default"),
        status: word(row.status, "status"),
        spentPaise: paise(row.spent_paise, "spent_paise"),
        spentText: text(row.spent_text, "spent_text"),
        calls: int(row.calls, "calls", 0, PAISE_MAX),
        minutes: minutes(row.minutes),
        avgPaisePerCall: optInt(row.avg_paise_per_call, "avg_paise_per_call", 0, PAISE_MAX),
        avgPerCallText: optText(row.avg_per_call_text, "avg_per_call_text"),
        avgCallSeconds: optInt(row.avg_call_seconds, "avg_call_seconds", 0, 100_000_000),
        share: share(row.share, "share"),
      };
    }),
    searches: { spentPaise: paise(s.spent_paise, "searches spent_paise"), spentText: text(s.spent_text, "searches spent_text"), searches: int(s.searches, "searches", 0, PAISE_MAX), share: share(s.share, "searches share") },
    balancePaise: int(x.balance_paise, "balance_paise", -PAISE_MAX, PAISE_MAX),
    balanceText: text(x.balance_text, "balance_text"),
    dailySpendPaise: optInt(x.daily_spend_paise, "daily_spend_paise", 0, PAISE_MAX),
    runwayDays: optInt(x.runway_days, "runway_days", 0, 100_000_000),
    runwayText: optText(x.runway_text, "runway_text"),
    spent24hPaise: paise(x.spent_24h_paise, "spent_24h_paise"),
    spent24hText: text(x.spent_24h_text, "spent_24h_text"),
    calls30d: int(x.calls_30d, "calls_30d", 0, PAISE_MAX),
    lastTopUp: last ? { at: optIso(last.at, "last_top_up.at") ?? bad("last_top_up.at"), amountPaise: paise(last.amount_paise, "last_top_up amount"), amountText: text(last.amount_text, "last_top_up amount_text") } : null,
    ...(rent ? { rent } : {}),
    ...(x.calls_from === "calls" ? { realCalls: true as const } : {}),
  };
}

const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/billing/usage-by-employee`;
};
export async function getUsageByEmployee(token: string, tenantId: string, days: UsageDays): Promise<UsageByEmployee> {
  oneOf(String(days), ["7", "30", "90"], "days");
  return parseUsageByEmployee(await apiRequest(`${base(tenantId)}?days=${days}`, token));
}
