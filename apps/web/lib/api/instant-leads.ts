import { CALL_RESULTS, CALL_STATES, HELD, SOURCE_KEYS, STOP_REASONS, isSourceKey, type Arrival, type CallResult, type CallState, type Held, type Page, type Queued, type SourceKey, type StopReason, type Summary } from "@/lib/instant-leads/types";

import { apiRequest } from "./client";
import { bad, bool, int, iso, list, oneOf, optIso, optStr, readRows, rec, uuid } from "./shape";

const base = (tenantId: string) => `/v1/tenants/${tenantId}/instant-leads`;
const among = <T extends string>(v: unknown, all: readonly T[]): T | null => (typeof v === "string" && (all as readonly string[]).includes(v) ? (v as T) : null);
/** A row of a source this screen does not know yet is shown under "Other", never dropped. */
const sourceOf = (v: unknown): SourceKey => (isSourceKey(v) && v !== "all" ? v : "other");

export function parseSummary(raw: unknown): Summary {
  const x = rec(raw, "instant_leads.summary");
  const rows = readRows(x.sources, "instant_leads.sources", (row) => {
    const s = rec(row, "source");
    return { key: oneOf(s.key, SOURCE_KEYS, "source.key"), state: oneOf(s.state, ["connected", "needs_attention", "not_connected", "not_available"] as const, "source.state"), count7d: int(s.count_7d, "source.count_7d"), countTotal: int(s.count_total, "source.count_total"), lastAt: optIso(s.last_at, "source.last_at"), pendingCount: typeof s.pending_count === "number" && Number.isInteger(s.pending_count) && s.pending_count > 0 && s.pending_count <= 1_000_000 ? s.pending_count : 0 };
  }, 40);
  // in the contract's order; "All" must be there (the page cannot be drawn without it)
  const sources = SOURCE_KEYS.flatMap((k) => rows.filter((r) => r.key === k).slice(0, 1));
  if (sources[0]?.key !== "all") bad("instant_leads.sources.all");
  const queue = rec(x.queue, "instant_leads.queue");
  const calling = rec(x.calling, "instant_leads.calling");
  return { sources, waitingFirstCall: int(queue.waiting_first_call, "queue.waiting_first_call"), needsRetry: int(queue.needs_retry, "queue.needs_retry"), mode: among(calling.mode, ["off", "test"] as const), ruleOn: bool(calling.rule_on, "calling.rule_on") };
}

export function parseArrival(row: unknown): Arrival {
  const x = rec(row, "arrival");
  const call = rec(x.call, "arrival.call");
  return {
    id: uuid(x.id, "arrival.id"),
    leadId: uuid(x.lead_id, "arrival.lead_id"),
    name: optStr(x.name, "arrival.name", 200),
    source: sourceOf(x.source),
    repeat: oneOf(x.kind, ["first", "repeat"] as const, "arrival.kind") === "repeat",
    receivedAt: iso(x.received_at, "arrival.received_at"),
    message: optStr(x.message, "arrival.message", 4000),
    call: { state: oneOf<CallState>(call.state, CALL_STATES, "call.state"), at: optIso(call.at, "call.at"), result: among<CallResult>(call.result, CALL_RESULTS), reason: among<StopReason>(call.reason, STOP_REASONS) },
  };
}

export function parseQueued(row: unknown): Queued {
  const x = rec(row, "queued");
  const held: Held | null = x.held === null || x.held === undefined ? null : (among(x.held, HELD) ?? "other"); // a new reason for waiting still reads as waiting, never as "due"
  return {
    leadId: uuid(x.lead_id, "queued.lead_id"),
    name: optStr(x.name, "queued.name", 200),
    source: sourceOf(x.source),
    receivedAt: iso(x.received_at, "queued.received_at"),
    group: oneOf(x.group, ["waiting_first_call", "needs_retry"] as const, "queued.group"),
    dueAt: iso(x.due_at, "queued.due_at"),
    attempts: int(x.attempts, "queued.attempts", 0, 1000),
    lastResult: among<CallResult>(x.last_result, CALL_RESULTS),
    held,
  };
}

function parsePage<T>(raw: unknown, what: string, parse: (row: unknown) => T): Page<T> {
  const x = rec(raw, what);
  list(x.items, `${what}.items`, 50);
  return { items: readRows(x.items, `${what}.items`, parse, 50), nextCursor: optStr(x.next_cursor, `${what}.next_cursor`, 500) };
}
export const parseActivity = (raw: unknown): Page<Arrival> => parsePage(raw, "instant_leads.activity", parseArrival);
export const parseQueue = (raw: unknown): Page<Queued> => parsePage(raw, "instant_leads.queue", parseQueued);

const query = (q: Record<string, string | null | undefined>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) if (v) p.set(k, v);
  return p.size ? `?${p}` : "";
};
export const fetchSummary = async (token: string, tenantId: string): Promise<Summary> => parseSummary(await apiRequest(`${base(tenantId)}/summary`, token));
export const fetchActivity = async (token: string, tenantId: string, q: { source: SourceKey; call: CallState | null; cursor: string | null }): Promise<Page<Arrival>> =>
  parseActivity(await apiRequest(`${base(tenantId)}/activity${query({ source: q.source, call: q.call, cursor: q.cursor, limit: "25" })}`, token));
export const fetchQueue = async (token: string, tenantId: string, q: { source: SourceKey; cursor: string | null }): Promise<Page<Queued>> =>
  parseQueue(await apiRequest(`${base(tenantId)}/queue${query({ source: q.source, cursor: q.cursor, limit: "25" })}`, token));
