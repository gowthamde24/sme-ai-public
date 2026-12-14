import { apiRequest } from "@/lib/api/client";
import { bool, int, iso, list, rec, str } from "@/lib/api/shape";

/**
 * A business seen whole (planner's P0 list 3 and 4; C1's docs/contracts/admin-console-business-views.md, #1421, switch ADMIN_ACTIONS): the health strip and setup checklist (profile360), "Why isn't it answering?" (diagnosis), one
 * timeline, and the call list and one call. Read only, metadata only: no audio, transcript, summary or message words; customers' names and numbers come masked. Every route needs the open `access_id` (15 minutes, with a
 * reason, the shop sees it). SERVER-SAFE except the `api*` calls.
 */
const opt = (v: unknown, what: string, max = 400): string | null => (v === undefined || v === null || v === "" ? null : str(v, what, max));
const optIso = (v: unknown, what: string): string | null => (v === undefined || v === null ? null : iso(v, what));

export type Profile360 = {
  health: { answering: boolean; creditsLow: boolean; paused: boolean; failedPayments30d: number; lastCallAt: string | null; openTickets: number };
  checklist: { key: string; done: boolean; text: string }[];
  counts: { calls30d: number; ticketsTotal: number };
};
export function parseProfile360(raw: unknown): Profile360 {
  const o = rec(raw, "profile360");
  const h = rec(o.health, "health");
  const c = rec(o.counts, "counts");
  return {
    health: {
      answering: bool(h.answering, "health.answering"),
      creditsLow: bool(h.credits_low, "health.credits_low"),
      paused: bool(h.paused, "health.paused"),
      failedPayments30d: int(h.failed_payments_30d, "health.failed_payments_30d"),
      lastCallAt: optIso(h.last_call_at, "health.last_call_at"),
      openTickets: int(h.open_tickets, "health.open_tickets"),
    },
    checklist: list(o.checklist, "checklist", 20).map((r) => {
      const x = rec(r, "checklist item");
      return { key: str(x.key, "checklist.key", 60), done: bool(x.done, "checklist.done"), text: str(x.text, "checklist.text", 200) };
    }),
    counts: { calls30d: int(c.calls_30d, "counts.calls_30d"), ticketsTotal: int(c.tickets_total, "counts.tickets_total") },
  };
}

export type CallRow = { id: string; at: string; direction: string; state: string; refuseReason: string | null; endReason: string | null; outcome: string | null; durationS: number | null; costText: string | null; provider: string | null; language: string | null; simulated: boolean; customer: string | null; phone: string | null };
export type CallDetail = CallRow & { answeredAt: string | null; endedAt: string | null; category: string | null; followUp: string | null; aiDisclosed: boolean | null };
function callOf(x: Record<string, unknown>): CallRow {
  return {
    id: str(x.id, "call.id", 60),
    at: iso(x.at, "call.at"),
    direction: str(x.direction, "call.direction", 20),
    state: str(x.state, "call.state", 30),
    refuseReason: opt(x.refuse_reason, "call.refuse_reason", 80),
    endReason: opt(x.end_reason, "call.end_reason", 80),
    outcome: opt(x.outcome, "call.outcome", 80),
    durationS: x.duration_s === undefined || x.duration_s === null ? null : int(x.duration_s, "call.duration_s"),
    costText: opt(x.cost_text, "call.cost_text", 40),
    provider: opt(x.provider, "call.provider", 40),
    language: opt(x.language, "call.language", 8),
    simulated: x.simulated === true,
    customer: opt(x.customer, "call.customer", 200),
    phone: opt(x.customer_phone, "call.customer_phone", 60),
  };
}
type Marker = string | null;
const markerOf = (v: unknown, keys: [string, string]): Marker => {
  if (v === undefined || v === null) return null;
  const m = rec(v, "next");
  return new URLSearchParams({ [keys[0]]: iso(m[keys[0]], `next.${keys[0]}`), [keys[1]]: str(m[keys[1]], `next.${keys[1]}`, 120) }).toString();
};
export function parseCalls(raw: unknown): { items: CallRow[]; next: Marker } {
  const o = rec(raw, "calls");
  return { items: list(o.items, "calls.items", 100).map((r) => callOf(rec(r, "call"))), next: markerOf(o.next, ["before_at", "before_id"]) };
}
export function parseCall(raw: unknown): CallDetail {
  const x = rec(raw, "call");
  return { ...callOf(x), answeredAt: optIso(x.answered_at, "answered_at"), endedAt: optIso(x.ended_at, "ended_at"), category: opt(x.category, "category", 80), followUp: opt(x.follow_up, "follow_up", 80), aiDisclosed: typeof x.ai_disclosed === "boolean" ? x.ai_disclosed : null };
}

export type Diagnosis = { answering: boolean; verdict: string; checks: { key: string; ok: boolean; text: string }[]; lastFailures: CallRow[] };
export function parseDiagnosis(raw: unknown): Diagnosis {
  const o = rec(raw, "diagnosis");
  return {
    answering: bool(o.answering, "answering"),
    verdict: str(o.verdict_text, "verdict_text", 400),
    checks: list(o.checks, "checks", 30).map((r) => {
      const x = rec(r, "check");
      return { key: str(x.key, "check.key", 60), ok: bool(x.ok, "check.ok"), text: str(x.text, "check.text", 300) };
    }),
    lastFailures: (o.last_failures === undefined || o.last_failures === null ? [] : list(o.last_failures, "last_failures", 10)).map((r) => callOf(rec(r, "call"))),
  };
}

export type TimelineItem = { at: string; kind: string; title: string; text: string | null; refType: string | null; refId: string | null; amountText: string | null };
export function parseTimeline(raw: unknown): { items: TimelineItem[]; next: Marker } {
  const o = rec(raw, "timeline");
  return {
    items: list(o.items, "timeline.items", 100).map((r) => {
      const x = rec(r, "timeline item");
      const ref = x.ref === undefined || x.ref === null ? null : rec(x.ref, "ref");
      return { at: iso(x.at, "item.at"), kind: str(x.kind, "item.kind", 30), title: str(x.title, "item.title", 300), text: opt(x.text, "item.text", 600), refType: ref ? opt(ref.type, "ref.type", 30) : null, refId: ref ? opt(ref.id, "ref.id", 80) : null, amountText: opt(x.amount_text, "item.amount_text", 40) };
    }),
    next: markerOf(o.next, ["before_at", "before_key"]),
  };
}

// ---- the API ----
const enc = encodeURIComponent;
const b = (t: string, path: string, access: string, extra = "") => `/v1/admin/businesses/${enc(t)}/${path}?access_id=${enc(access)}${extra}`;
export const apiProfile360 = async (token: string, t: string, access: string) => parseProfile360(await apiRequest(b(t, "profile360", access), token));
export const apiDiagnosis = async (token: string, t: string, access: string) => parseDiagnosis(await apiRequest(b(t, "diagnosis", access), token));
export const apiTimeline = async (token: string, t: string, access: string, marker: string | null) => parseTimeline(await apiRequest(b(t, "timeline", access, `&limit=20${marker ? `&${marker}` : ""}`), token));
export const apiCalls = async (token: string, t: string, access: string, f: { marker: string | null; state: string | null; direction: string | null }) =>
  parseCalls(await apiRequest(b(t, "calls", access, `&limit=30${f.state ? `&state=${enc(f.state)}` : ""}${f.direction ? `&direction=${enc(f.direction)}` : ""}${f.marker ? `&${f.marker}` : ""}`), token));
export const apiCall = async (token: string, t: string, id: string, access: string) => parseCall(await apiRequest(b(t, `calls/${enc(id)}`, access), token));

/** A page marker from the address (only the known names, bounded) for the next request. */
export function pageMarker(q: Record<string, string | string[] | undefined>, idKey: "before_id" | "before_key"): string | null {
  const at = typeof q.before_at === "string" && q.before_at.length <= 40 ? q.before_at : null;
  const id = typeof q[idKey] === "string" && (q[idKey] as string).length <= 120 ? (q[idKey] as string) : null;
  return at && id ? new URLSearchParams({ before_at: at, [idKey]: id }).toString() : null;
}

// ---- the made-up sample (mock) ----
const ago = (now: Date, m: number) => new Date(now.getTime() - m * 60_000).toISOString();
const call = (now: Date, i: number, over: Partial<Record<string, unknown>> = {}) => ({ id: `call-${i}`, at: ago(now, 60 * i + 7), direction: i % 3 === 0 ? "outbound" : "inbound", state: i === 2 ? "failed" : "completed", refuse_reason: null, end_reason: i === 2 ? "error" : "hangup", outcome: i === 2 ? null : i % 2 ? "lead" : "question", duration_s: i === 2 ? 0 : 60 + i * 13, cost_paise: 500, cost_text: "₹5", provider: "voicelink", language: "te", simulated: false, customer: "R•••• K••••", customer_phone: "+•• ••••• ••2" + i, ...over });
export function sampleProfile360Json(now: Date) {
  return {
    business: {},
    health: { answering: true, credits_low: true, paused: false, failed_payments_30d: 0, last_call_at: ago(now, 7), open_tickets: 1 },
    checklist: [
      { key: "number", done: true, text: "A phone number is set up" },
      { key: "voice", done: true, text: "The voice is chosen" },
      { key: "rules", done: true, text: "Answers for prices are saved" },
      { key: "whatsapp", done: false, text: "WhatsApp is connected" },
      { key: "credits", done: false, text: "Credits for a week of calls" },
    ],
    counts: { calls_30d: 214, tickets_total: 3 },
    controls: null,
  };
}
export function sampleDiagnosisJson(now: Date) {
  return {
    answering: true,
    verdict_text: "The assistant is answering calls. Credits are low: ₹40 left.",
    checks: [
      { key: "workspace", ok: true, text: "The workspace is active" },
      { key: "paused_by_support", ok: true, text: "Not paused by support" },
      { key: "assistant_live", ok: true, text: "The assistant is live" },
      { key: "phone_number", ok: true, text: "The phone number is connected" },
      { key: "inbound_on", ok: true, text: "Incoming calls are switched on" },
      { key: "credits", ok: false, text: "₹40 of credits left: about 8 minutes" },
    ],
    last_failures: [call(now, 2)],
  };
}
export function sampleTimelineJson(now: Date) {
  return {
    items: [
      { at: ago(now, 7), kind: "call", title: "Incoming call · 1 min 13 s", text: "Lead", ref: { type: "call", id: "call-1" } },
      { at: ago(now, 50), kind: "ticket", title: "Ticket opened: Calls cut after 10 seconds", text: "Urgent", ref: { type: "ticket", id: "t1" } },
      { at: ago(now, 300), kind: "note", title: "Note by Gowtham", text: "Owner prefers Telugu.", ref: null },
      { at: ago(now, 1500), kind: "invoice", title: "Top-up invoice S19-2627-000101", text: null, ref: { type: "invoice", id: "S19-2627-000101" }, amount_text: "₹1,180" },
      { at: ago(now, 2900), kind: "support_action", title: "Support viewed the account", text: "Reason: a support ticket", ref: null },
    ],
    next: null,
  };
}
export function sampleCallsJson(now: Date) {
  return { items: [1, 2, 3, 4, 5, 6].map((i) => call(now, i)), next: null };
}
export function sampleCallJson(now: Date, id: string) {
  const i = Number(id.replace(/\D/g, "")) || 1;
  return { ...call(now, i), answered_at: i === 2 ? null : ago(now, 60 * i + 7), ended_at: ago(now, 60 * i + 5), category: "price enquiry", follow_up: i % 2 ? "send quote" : null, ai_disclosed: true };
}
