import { apiRequest } from "./client";
import { bad, bool, int, iso, list, oneOf, optStr, readRows, rec, str, uuid } from "./shape";

/** Send what the customer asks for on WhatsApp (C1's docs/contracts/send-on-request.md, 1 Dec 2026; API flag SEND_ON_REQUEST, 404 while off). SERVER ONLY. Money always asks the owner. */
export const SEND_TYPES = ["photos", "catalogue", "booking_details", "quote"] as const;
export type SendType = (typeof SEND_TYPES)[number];
export const DAILY_LIMIT = { min: 1, max: 20 } as const;
export const ON_CALL_SAMPLES = ["todo", "whatsapp"] as const;
export const ON_CALL_BLOCKED = ["whatsapp_not_connected", "automatic_sending_off", "first_message_not_approved"] as const;
/** What happens when a caller asks for photos (C1, 26 Dec 2026): a to-do for the owner (the default) or photos on WhatsApp; `blockedBy` says why photos could not go right now. Absent = an API without it = no row. */
export type OnCall = { samples: (typeof ON_CALL_SAMPLES)[number]; blockedBy: (typeof ON_CALL_BLOCKED)[number] | null };
export type SendSettings = { types: Record<SendType, boolean>; dailyLimit: number; sending: { connected: boolean; reason: "whatsapp_not_connected" | "sending_off" | null }; onCall?: OnCall };
export const OUTCOMES = ["sent", "queued", "waiting_for_window", "asked_you", "not_sent"] as const;
export const REASONS = ["money", "no_permission", "window_closed", "stopped", "daily_limit", "nothing_to_send", "not_their_booking", "quote_needs_you", "not_connected", "type_off"] as const;
export type SendRow = { id: string; at: string; leadId: string; name: string | null; type: SendType; what: string[]; outcome: (typeof OUTCOMES)[number]; reason: (typeof REASONS)[number] | null };
export type SendLog = { items: SendRow[]; nextCursor: string | null };
export type SendPatch = { types?: Partial<Record<SendType, boolean>>; dailyLimit?: number; onCall?: { samples: (typeof ON_CALL_SAMPLES)[number] } };

const base = (tenantId: string) => `/v1/tenants/${tenantId}/send-on-request`;
export function parseSendSettings(raw: unknown): SendSettings {
  const x = rec(raw, "send_on_request");
  const types = rec(x.types, "send_on_request.types");
  const sending = rec(x.sending, "send_on_request.sending");
  const connected = bool(sending.connected, "sending.connected");
  return {
    // a type the answer does not name reads off: nothing is ever shown as on that the API did not say
    types: Object.fromEntries(SEND_TYPES.map((k) => [k, types[k] === undefined ? false : bool(rec(types[k], `types.${k}`).on, `types.${k}.on`)])) as Record<SendType, boolean>,
    dailyLimit: int(x.daily_limit_per_customer, "daily_limit_per_customer", DAILY_LIMIT.min, DAILY_LIMIT.max),
    sending: { connected, reason: connected ? null : sending.reason === "whatsapp_not_connected" ? "whatsapp_not_connected" : "sending_off" },
    ...parseOnCall(x.on_call),
  };
}
/** Read leniently: null, absent or anything the web does not know means no row (never a failure of the page); an unknown reason is read as no reason. */
function parseOnCall(v: unknown): { onCall: OnCall } | Record<string, never> {
  if (typeof v !== "object" || v === null || Array.isArray(v)) return {};
  const o = v as Record<string, unknown>;
  if (!(ON_CALL_SAMPLES as readonly unknown[]).includes(o.samples)) return {};
  const blockedBy = (ON_CALL_BLOCKED as readonly unknown[]).includes(o.blocked_by) ? (o.blocked_by as OnCall["blockedBy"]) : null;
  return { onCall: { samples: o.samples as OnCall["samples"], blockedBy } };
}
export function parseSendRow(raw: unknown): SendRow {
  const x = rec(raw, "send");
  return {
    id: uuid(x.id, "send.id"),
    at: iso(x.at, "send.at"),
    leadId: uuid(x.lead_id, "send.lead_id"),
    name: optStr(x.name, "send.name", 200),
    type: oneOf(x.type, SEND_TYPES, "send.type"),
    what: list(x.what ?? [], "send.what", 20).map((w) => str(w, "send.what", 120)),
    outcome: oneOf(x.outcome, OUTCOMES, "send.outcome"),
    reason: (REASONS as readonly unknown[]).includes(x.reason) ? (x.reason as SendRow["reason"]) : null,
  };
}
export function parseSendLog(raw: unknown): SendLog {
  const x = rec(raw, "send_log");
  list(x.items, "send_log.items", 100);
  return { items: readRows(x.items, "send_log.items", parseSendRow, 100), nextCursor: optStr(x.next_cursor, "send_log.next_cursor", 500) };
}
/** The body of a change: only what changed. A type that is not one of the four, or a limit outside 1 to 20, is refused here. */
export function sendPatchBody(p: SendPatch): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  if (p.types) body.types = Object.fromEntries(Object.entries(p.types).map(([k, on]) => (SEND_TYPES.includes(k as SendType) && typeof on === "boolean" ? [k, { on }] : bad("send type"))));
  if (p.dailyLimit !== undefined) body.daily_limit_per_customer = int(p.dailyLimit, "daily limit", DAILY_LIMIT.min, DAILY_LIMIT.max);
  // only when the owner changed that row: an API without on_call refuses an unknown field
  if (p.onCall) body.on_call = { samples: oneOf(p.onCall.samples, ON_CALL_SAMPLES, "on_call.samples") };
  if (Object.keys(body).length === 0) bad("send change");
  return body;
}
export const getSendSettings = async (token: string, tenantId: string): Promise<SendSettings> => parseSendSettings(await apiRequest(base(tenantId), token));
export const putSendSettings = async (token: string, tenantId: string, patch: SendPatch): Promise<SendSettings> => parseSendSettings(await apiRequest(base(tenantId), token, { method: "PUT", body: JSON.stringify(sendPatchBody(patch)) }));
export const getSendLog = async (token: string, tenantId: string, cursor: string | null): Promise<SendLog> =>
  parseSendLog(await apiRequest(`${base(tenantId)}/log?${new URLSearchParams({ limit: "25", ...(cursor ? { cursor } : {}) })}`, token));

/** Only a missing WhatsApp may be called "not connected": `connected` is also false while every switch is off (reason "sending_off"), and the open switches say that themselves (26 Dec 2026: a connected shop read "WhatsApp sending is not connected"). */
export const whatsappMissing = (s: SendSettings): boolean => s.sending.reason === "whatsapp_not_connected";
