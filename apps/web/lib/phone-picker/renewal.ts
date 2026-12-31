import { ApiAuthError, ApiRequestError, apiRequest } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { formatRupeesShort } from "@/lib/money";
import { numberRenewal, numberRenewNow } from "@/lib/screens/flag";

import { displayNumber, NUMBER_TYPES, type NumberType } from "./types";

/**
 * Renewing numbers (owner, 15 Dec 2026; C1's contract for Release D). Additive on `GET /v1/tenants/{t}/numbers`: per number `lifecycle` (active | ending | held | released; `state` keeps
 * today's words), `renewal` (on | off), `renews_on` or `ends_on` (Indian calendar days), `rent_text`, `rent_state`; and `limit` {max_numbers, count, can_add, reason} and `stock_alerts` {mobile}.
 * `POST /numbers/{id}/renewal {renew}` (Owner + second factor) stops or keeps renewing; `PUT /numbers/stock-alert {type:"mobile", enabled}` (Owner or Admin). An API without these fields
 * is "not offered" (null): the page stays as it was. SERVER ONLY.
 */
export const LIFECYCLES = ["active", "ending", "held", "released"] as const;
export type Lifecycle = (typeof LIFECYCLES)[number];
/** The states the screens show (docs/contracts/number-renewal.md, part 2; the answer's key is `rent_state`): within 7 days of the paid month's end, in grace, held (waiting for credits), released. */
export const NUMBER_STATES = ["active", "due_soon", "grace", "held", "released"] as const;
export type NumberState = (typeof NUMBER_STATES)[number];
export type PlannedNumber = { id: string; number: string; display: string; type: NumberType; lifecycle: Lifecycle; renewal: "on" | "off"; renewsOn: string | null; endsOn: string | null; rentText: string; /** The day the paid month ends, and (held or stopped) the day the number is released: Indian calendar days. */ state?: NumberState | null; paidUntil?: string | null; releaseOn?: string | null };
export type NumbersPlan = { numbers: PlannedNumber[]; canAdd: boolean; addReason: string | null; max: number; stockAlertMobile: boolean };
export type RenewalResult = { ok: true; number: PlannedNumber } | { ok: false; error: "step_up" | "held" | "released" | "no_rent" | "forbidden" | "down" };
/** "Renew now": the whole price from the credits, or nothing (`credits`: add credits first). */
export type RenewNowResult = { ok: true; number: PlannedNumber } | { ok: false; error: "step_up" | "credits" | "released" | "no_rent" | "forbidden" | "down" };

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const day = (v: unknown): string | null => (typeof v === "string" && DAY.test(v) ? v : null);
/** `paid_until` comes as a moment ("2027-01-18T04:00:00+00:00", C1's numbers list and PlannedOut), the others as India days: the India calendar day of that moment (a late evening in UTC is already the next day in India). */
const indiaDay = (v: unknown): string | null => {
  if (typeof v !== "string") return null;
  if (DAY.test(v)) return v;
  if (!/^\d{4}-\d{2}-\d{2}T/.test(v)) return null;
  const t = new Date(v);
  return Number.isNaN(t.getTime()) ? null : t.toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
};
/** The price alone: C1's `rent_text` reads "₹499 a month" (the words around it are ours), so prefer the number of paise when the answer has one, else cut the " a month". */
const priceOf = (x: Record<string, unknown>): string => {
  for (const k of ["rent_paise", "monthly_price_paise"] as const) {
    const v = x[k];
    if (Number.isInteger(v) && (v as number) > 0 && (v as number) < 100_000_000) return formatRupeesShort(v as number);
  }
  return typeof x.rent_text === "string" && x.rent_text.length <= 30 ? x.rent_text.replace(/\s+a month\s*$/i, "") : "";
};

export function parsePlanned(row: unknown): PlannedNumber | null {
  if (typeof row !== "object" || row === null) return null;
  const x = row as Record<string, unknown>;
  const lifecycle = LIFECYCLES.find((l) => l === x.lifecycle);
  const type = NUMBER_TYPES.find((t) => t === x.type);
  if (!lifecycle || !type || typeof x.id !== "string" || !isCanonicalUuid(x.id) || typeof x.number !== "string" || x.number.length > 20) return null;
  return { id: x.id, number: x.number, display: displayNumber(x.number), type, lifecycle, renewal: x.renewal === "off" || x.renewal === "stopped" ? "off" : "on", renewsOn: day(x.renews_on), endsOn: day(x.ends_on), rentText: priceOf(x), state: NUMBER_STATES.find((v) => v === x.rent_state) ?? null, /* the key is `rent_state`: `state` keeps today's call words (calls_on, getting_ready ...) */ paidUntil: indiaDay(x.paid_until), releaseOn: day(x.release_on) };
}

/** The renewal part of the numbers answer, or null when the API does not have it yet (no `limit`). */
export function parsePlan(json: unknown): NumbersPlan | null {
  if (typeof json !== "object" || json === null) return null;
  const x = json as Record<string, unknown>;
  const limit = typeof x.limit === "object" && x.limit !== null ? (x.limit as Record<string, unknown>) : null;
  if (!limit || !Array.isArray(x.numbers)) return null;
  const alerts = typeof x.stock_alerts === "object" && x.stock_alerts !== null ? (x.stock_alerts as Record<string, unknown>) : {};
  return {
    numbers: x.numbers.map(parsePlanned).filter((n): n is PlannedNumber => n !== null),
    canAdd: limit.can_add === true,
    addReason: typeof limit.reason === "string" ? limit.reason : null,
    max: typeof limit.max_numbers === "number" ? limit.max_numbers : 2,
    stockAlertMobile: alerts.mobile === true,
  };
}

const base = (tenantId: string) => `/v1/tenants/${tenantId}/numbers`;

/** A made-up plan for the test screen (`mock`): one landline renewing next month. */
export const samplePlan = (): NumbersPlan => ({
  numbers: [{ id: "00000000-0000-4000-8000-0000000000a1", number: "+914071234567", display: displayNumber("+914071234567"), type: "landline", lifecycle: "active", renewal: "on", renewsOn: "2027-01-15", endsOn: null, rentText: "₹499" }],
  canAdd: false,
  addReason: "already_has_number",
  max: 2,
  stockAlertMobile: false,
});

export async function readPlan(token: string, tenantId: string): Promise<NumbersPlan | null> {
  const mode = numberRenewal();
  if (mode === "off" || !isCanonicalUuid(tenantId)) return null;
  if (mode === "mock") return samplePlan();
  try {
    return parsePlan(await apiRequest(base(tenantId), token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

export async function setRenewal(token: string, tenantId: string, id: string, renew: boolean): Promise<RenewalResult> {
  if (numberRenewal() === "off" || !isCanonicalUuid(tenantId) || !isCanonicalUuid(id)) return { ok: false, error: "down" };
  if (numberRenewal() === "mock") {
    const n = samplePlan().numbers[0];
    return { ok: true, number: renew ? n : { ...n, id, lifecycle: "ending", renewal: "off", renewsOn: null, endsOn: "2027-01-14" } };
  }
  try {
    const n = parsePlanned(await apiRequest(`${base(tenantId)}/${id}/renewal`, token, { method: "POST", body: JSON.stringify({ renew }) }));
    return n ? { ok: true, number: n } : { ok: false, error: "down" };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof ApiRequestError) {
      if (error.status === 403) return { ok: false, error: (error.code === "mfa_required" || error.code === "step_up_required") ? "step_up" : "forbidden" };
      if (error.status === 409) return { ok: false, error: error.reason === "held" ? "held" : error.reason === "no_rent" ? "no_rent" : "released" };
    }
    return { ok: false, error: "down" };
  }
}

export async function setStockAlert(token: string, tenantId: string, enabled: boolean): Promise<boolean> {
  if (numberRenewal() === "off" || !isCanonicalUuid(tenantId)) return false;
  if (numberRenewal() === "mock") return true;
  try {
    await apiRequest(`${base(tenantId)}/stock-alert`, token, { method: "PUT", body: JSON.stringify({ type: "mobile", enabled }) });
    return true;
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return false;
  }
}

/** "Renew now" (Owner + second factor): takes the month now from the credits, whole or nothing. 402 `credits_needed`: add credits first; 409: held / released. */
export async function renewNow(token: string, tenantId: string, id: string): Promise<RenewNowResult> {
  if (numberRenewal() === "off" || numberRenewNow() === "off" || !isCanonicalUuid(tenantId) || !isCanonicalUuid(id)) return { ok: false, error: "down" };
  if (numberRenewNow() === "mock") return { ok: true, number: { ...samplePlan().numbers[0], id } };
  try {
    const n = parsePlanned(await apiRequest(`${base(tenantId)}/${id}/renew-now`, token, { method: "POST", body: JSON.stringify({}) }));
    return n ? { ok: true, number: n } : { ok: false, error: "down" };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof ApiRequestError) {
      if (error.status === 402) return { ok: false, error: "credits" };
      if (error.status === 403) return { ok: false, error: (error.code === "mfa_required" || error.code === "step_up_required") ? "step_up" : "forbidden" };
      if (error.status === 409) return { ok: false, error: error.reason === "released" ? "released" : error.reason === "no_rent" ? "no_rent" : "down" }; // (a held number is made active by this very press: no "held" here)
    }
    return { ok: false, error: "down" };
  }
}
