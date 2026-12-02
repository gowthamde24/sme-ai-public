import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * Settings > Limits on the API's own answer (C1's docs/contracts/activity-limits.md): `GET /v1/tenants/{t}/limits` (Owner, Admin). The page shows what the database says and never computes a mode itself; `PUT /limits` is the Owner's and tighten-only (see putLimits; lib/limits/put.ts checks what is sent) (PUT /limits, tighten-only,
 * is the Owner's and is not offered in the app yet). A locked kind (quotes, price changes, payments, deleting data, a sensitive message) always asks the Owner: no toggle. Call kinds exist only once the assistant's settings were saved.
 */
export const KIND_KEYS = ["message_routine", "message_other", "message_sensitive", "call_prices", "call_visits", "call_media", "call_dues", "quote_send", "price_change", "payment", "delete_data"] as const;
export type KindKey = (typeof KIND_KEYS)[number];
export type LimitKind = { kind: KindKey; mode: "alone" | "needs_ok"; locked: boolean; /** the key `PUT /limits` takes for it (null = nothing to change) */ field: string | null; canTighten: boolean };
export type Cap = { key: "messages_per_customer_per_day" | "call_discount_percent" | "call_big_order_paise"; value: number | null; unit: string; field: string | null; canTighten: boolean };
export type CallHours = { days: number[]; from: number; to: number; source: "assistant" | "call_settings" | "default"; canTighten: boolean };
export type LimitsOut = {
  workspaceOn: boolean;
  platformOn: boolean;
  assistantSaved: boolean;
  kinds: LimitKind[];
  caps: Cap[];
  messageHours: { start: number; end: number; canTighten: boolean } | null;
  callHours: CallHours | null;
  /** What really applies (the API computes it; C1 2 Dec 2026): the messages window (outbox quiet hours) and the call hours cut to the legal 10:00 to 21:00. null = an API that does not send it yet. */
  effective: { messages: { start: number; end: number } | null; calls: { days: number[]; from: number; to: number; narrowedBy: string } | null } | null;
};

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const int = (v: unknown, min: number, max: number): number | null => (typeof v === "number" && Number.isInteger(v) && v >= min && v <= max ? v : null);

export function parseLimits(json: unknown): LimitsOut {
  if (!isRec(json) || !Array.isArray(json.kinds) || !isRec(json.workspace)) throw new ApiContractError("Unexpected limits.");
  const kinds: LimitKind[] = [];
  for (const k of json.kinds.slice(0, 30)) {
    if (!isRec(k) || !(KIND_KEYS as readonly unknown[]).includes(k.kind) || (k.mode !== "alone" && k.mode !== "needs_ok")) continue; // a kind we do not know is left out, never drawn wrong
    kinds.push({ kind: k.kind as KindKey, mode: k.mode, locked: k.locked === true, field: typeof k.field === "string" && /^[a-z_]{1,40}$/.test(k.field) ? k.field : null, canTighten: k.can_tighten === true && k.locked !== true });
  }
  const caps: Cap[] = [];
  for (const c of Array.isArray(json.caps) ? json.caps.slice(0, 10) : []) {
    if (!isRec(c) || !["messages_per_customer_per_day", "call_discount_percent", "call_big_order_paise"].includes(String(c.key))) continue;
    const value = c.value === null ? null : int(c.value, 0, 1_000_000_000_000);
    if (c.value !== null && value === null) continue;
    caps.push({ key: c.key as Cap["key"], value, unit: typeof c.unit === "string" ? c.unit.slice(0, 20) : "", field: typeof c.field === "string" && /^[a-z_]{1,40}$/.test(c.field) ? c.field : null, canTighten: c.can_tighten === true });
  }
  const q = isRec(json.quiet_hours) ? json.quiet_hours : null;
  const m = q && isRec(q.messages) ? q.messages : null;
  const c = q && isRec(q.calls) ? q.calls : null;
  const start = m ? int(m.start_hour, 0, 23) : null;
  const end = m ? int(m.end_hour, 0, 24) : null;
  const from = c ? int(c.from_minute, 0, 1440) : null;
  const to = c ? int(c.to_minute, 0, 1440) : null;
  const days = c && Array.isArray(c.days) ? c.days.filter((d): d is number => typeof d === "number" && Number.isInteger(d) && d >= 0 && d <= 7).slice(0, 7) : [];
  const ef = isRec(json.effective) ? json.effective : null;
  const em = ef && isRec(ef.messages) ? ef.messages : null;
  const ec = ef && isRec(ef.calls) ? ef.calls : null;
  const eStart = em ? int(em.quiet_start_hour, 0, 23) : null;
  const eEnd = em ? int(em.quiet_end_hour, 0, 24) : null;
  const eFrom = ec ? int(ec.from_minute, 0, 1440) : null;
  const eTo = ec ? int(ec.to_minute, 0, 1440) : null;
  const eDays = ec && Array.isArray(ec.days) ? ec.days.filter((d): d is number => typeof d === "number" && Number.isInteger(d) && d >= 1 && d <= 7).slice(0, 7) : [];
  const effective = ef ? { messages: eStart !== null && eEnd !== null ? { start: eStart, end: eEnd } : null, calls: eFrom !== null && eTo !== null && ec ? { days: eDays, from: eFrom, to: eTo, narrowedBy: typeof ec.narrowed_by === "string" ? ec.narrowed_by.slice(0, 20) : "" } : null } : null;
  return {
    effective,
    workspaceOn: json.workspace.on !== false,
    platformOn: json.workspace.platform_on !== false,
    assistantSaved: json.assistant_saved === true,
    kinds,
    caps,
    messageHours: start !== null && end !== null ? { start, end, canTighten: true } : null,
    callHours: from !== null && to !== null && c ? { days, from, to, source: c.source === "assistant" || c.source === "call_settings" ? c.source : "default", canTighten: c.can_tighten === true } : null,
  };
}

export async function getLimits(token: string, tenantId: string): Promise<LimitsOut> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return parseLimits(await apiRequest(`/v1/tenants/${tenantId}/limits`, token));
}

/**
 * `PUT /v1/tenants/{t}/limits` (Owner only; no second factor, because it can only make things safer): ALL OR NOTHING, tighten-only. The body has been through lib/limits/put.ts. The answer is the new `GET /limits` body.
 * 422 `would_loosen` (with `field`), 422 `invalid` / `unknown_field`, 409 `not_saved` (the AI assistant's settings were never saved), 409 `limits_elsewhere` (the call settings hold the call hours), 403 for anyone but the Owner.
 */
export async function putLimits(token: string, tenantId: string, body: Record<string, unknown>): Promise<LimitsOut> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return parseLimits(await apiRequest(`/v1/tenants/${tenantId}/limits`, token, { method: "PUT", body: JSON.stringify(body) }));
}

