import { ApiAuthError, ApiRequestError, apiRequest } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { numberRenewal } from "@/lib/screens/flag";

import { displayNumber, NUMBER_TYPES, type NumberType } from "./types";

/**
 * Renewing numbers (owner, 15 Dec 2026; C1's contract for Release D). Additive on `GET /v1/tenants/{t}/numbers`: per number `lifecycle` (active | ending | held | released; `state` keeps
 * today's words), `renewal` (on | off), `renews_on` or `ends_on` (Indian calendar days), `rent_text`, `rent_state`; and `limit` {max_numbers, count, can_add, reason} and `stock_alerts` {mobile}.
 * `POST /numbers/{id}/renewal {renew}` (Owner + second factor) stops or keeps renewing; `PUT /numbers/stock-alert {type:"mobile", enabled}` (Owner or Admin). An API without these fields
 * is "not offered" (null): the page stays as it was. SERVER ONLY.
 */
export const LIFECYCLES = ["active", "ending", "held", "released"] as const;
export type Lifecycle = (typeof LIFECYCLES)[number];
export type PlannedNumber = { id: string; number: string; display: string; type: NumberType; lifecycle: Lifecycle; renewal: "on" | "off"; renewsOn: string | null; endsOn: string | null; rentText: string };
export type NumbersPlan = { numbers: PlannedNumber[]; canAdd: boolean; addReason: string | null; max: number; stockAlertMobile: boolean };
export type RenewalResult = { ok: true; number: PlannedNumber } | { ok: false; error: "step_up" | "held" | "released" | "forbidden" | "down" };

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const day = (v: unknown): string | null => (typeof v === "string" && DAY.test(v) ? v : null);

export function parsePlanned(row: unknown): PlannedNumber | null {
  if (typeof row !== "object" || row === null) return null;
  const x = row as Record<string, unknown>;
  const lifecycle = LIFECYCLES.find((l) => l === x.lifecycle);
  const type = NUMBER_TYPES.find((t) => t === x.type);
  if (!lifecycle || !type || typeof x.id !== "string" || !isCanonicalUuid(x.id) || typeof x.number !== "string" || x.number.length > 20) return null;
  return { id: x.id, number: x.number, display: displayNumber(x.number), type, lifecycle, renewal: x.renewal === "off" ? "off" : "on", renewsOn: day(x.renews_on), endsOn: day(x.ends_on), rentText: typeof x.rent_text === "string" && x.rent_text.length <= 20 ? x.rent_text : "" };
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
      if (error.status === 403) return { ok: false, error: error.code === "step_up_required" ? "step_up" : "forbidden" };
      if (error.status === 409) return { ok: false, error: error.reason === "held" ? "held" : "released" };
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
