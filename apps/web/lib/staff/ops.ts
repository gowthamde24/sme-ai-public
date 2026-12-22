import { apiRequest } from "@/lib/api/client";
import { bool, int, iso, list, rec, str, uuid } from "@/lib/api/shape";

import { type AuditFilter, filterParams } from "./audit-filter";

/**
 * Screens for staff APIs that had none (planner's P0 list from reports/console-design-benchmark-13dec.md, 13 Dec 2026): Alerts (with acknowledge), webhook failures, the Audit log, notes on a business, a ticket made by hand.
 * The routes exist (docs/contracts/admin-console.md, phase 2 and the support gaps of supabase 992300); nothing new is asked of the API. SERVER-SAFE except the `api*` calls.
 */
const opt = (v: unknown, what: string, max = 400): string | null => (v === undefined || v === null || v === "" ? null : str(v, what, max));

// ---- alerts (owner, support) ----
/** The provider-expiry alert names the kind in the database's own word ("A provider did expires in 5 days"): said in plain words. Any other title is kept as sent. */
const EXPIRY_WORDS: Record<string, string> = { did: "A phone number", channel: "A calling channel", client: "A provider account", other: "A provider service" };
export const plainAlertTitle = (title: string): string => title.replace(/^A provider (did|channel|client|other) (?=has expired|expires)/, (_m, kind: string) => `${EXPIRY_WORDS[kind]} `);
export type Alert = { id: string; kind: string; severity: "warn" | "over"; title: string; detail: string | null; at: string; acknowledged: boolean };
/** One odd alert never hides the others (18 Dec 2026): a severity from a newer API reads as "warn", and a row that cannot be read at all is left out; the list itself must still be a list. */
export function parseAlerts(raw: unknown): Alert[] {
  return list(rec(raw, "alerts").items, "alerts.items", 200).flatMap((r) => {
    try {
      const x = rec(r, "alert");
      return [{ id: uuid(x.id, "alert.id"), kind: str(x.kind, "alert.kind", 60), severity: x.severity === "over" ? ("over" as const) : ("warn" as const), title: plainAlertTitle(str(x.title, "alert.title", 300)), detail: opt(x.detail, "alert.detail", 1000), at: iso(x.created_at, "alert.created_at"), acknowledged: bool(x.acknowledged, "alert.acknowledged") }];
    } catch {
      return [];
    }
  });
}

// ---- webhook failures (owner, support) ----
export type HookFailure = { tenantId: string; business: string; endpointId: string; since: string | null; events: string[]; dead7d: number; lastError: string | null; lastStatus: number | null };
export function parseHookFailures(raw: unknown): HookFailure[] {
  return list(rec(raw, "webhook failures").items, "webhook_failures.items", 200).map((r) => {
    const x = rec(r, "webhook failure");
    return {
      tenantId: uuid(x.tenant_id, "tenant_id"),
      business: str(x.business_name, "business_name", 200),
      endpointId: str(x.endpoint_id, "endpoint_id", 60),
      since: x.failing_since === null || x.failing_since === undefined ? null : iso(x.failing_since, "failing_since"),
      events: Array.isArray(x.events) ? x.events.filter((e): e is string => typeof e === "string").slice(0, 20) : [],
      dead7d: x.dead_7d === undefined || x.dead_7d === null ? 0 : int(x.dead_7d, "dead_7d"),
      lastError: opt(x.last_error, "last_error", 300),
      lastStatus: x.last_status_code === undefined || x.last_status_code === null ? null : int(x.last_status_code, "last_status_code", 0, 999),
    };
  });
}

// ---- audit log (owner) ----
export type AuditRow = { id: string; at: string; staff: string; action: string; tenantId: string | null; scope: string | null; reasonCode: string | null; reasonText: string | null; target: string | null; customerVisible: boolean };
export type AuditPage = { items: AuditRow[]; nextCursor: string | null };
export function parseAudit(raw: unknown): AuditPage {
  const o = rec(raw, "audit");
  return {
    items: list(o.items, "audit.items", 200).map((r) => {
      const x = rec(r, "audit row");
      const s = rec(x.staff, "audit.staff");
      const kind = opt(x.target_kind, "target_kind", 60);
      const id = opt(x.target_id, "target_id", 120);
      return {
        id: uuid(x.id, "audit.id"),
        at: iso(x.at, "audit.at"),
        staff: str(s.name, "audit.staff.name", 200),
        action: str(x.action, "audit.action", 60),
        tenantId: x.tenant_id === null || x.tenant_id === undefined ? null : uuid(x.tenant_id, "audit.tenant_id"),
        scope: opt(x.scope, "scope", 60),
        reasonCode: opt(x.reason_code, "reason_code", 60),
        reasonText: opt(x.reason_text, "reason_text", 400),
        target: kind ? (id ? `${kind} ${id}` : kind) : null,
        customerVisible: x.customer_visible === true,
      };
    }),
    nextCursor: o.next_cursor === null || o.next_cursor === undefined ? null : str(o.next_cursor, "next_cursor", 400),
  };
}

// ---- notes on a business (owner, support) ----
export type Note = { id: string; at: string; staff: string; body: string };
export function parseNotes(raw: unknown): Note[] {
  return list(rec(raw, "notes").items, "notes.items", 200).map((r) => {
    const x = rec(r, "note");
    return { id: uuid(x.id, "note.id"), at: iso(x.at, "note.at"), staff: str(rec(x.staff, "note.staff").name, "note.staff.name", 200), body: str(x.body, "note.body", 1000) };
  });
}

// ---- the API ----
const enc = encodeURIComponent;
const post = (token: string, path: string, body: unknown) => apiRequest(path, token, { method: "POST", body: JSON.stringify(body) });
export const apiAlerts = async (token: string, all: boolean) => parseAlerts(await apiRequest(`/v1/admin/alerts${all ? "?include_acknowledged=true" : ""}`, token));
export const apiAckAlert = async (token: string, id: string) => void (await post(token, `/v1/admin/alerts/${enc(id)}/ack`, {}));
export const apiHookFailures = async (token: string) => parseHookFailures(await apiRequest("/v1/admin/webhook-failures?limit=50", token));
export async function apiAudit(token: string, f: { tenantId: string | null; staffId: string | null; cursor: string | null; filter?: AuditFilter }): Promise<AuditPage> {
  const q = new URLSearchParams([["limit", "50"], ...(f.tenantId ? [["tenant_id", f.tenantId]] : []), ...(f.staffId ? [["staff_id", f.staffId]] : []), ...(f.cursor ? [["cursor", f.cursor]] : []), ...(f.filter ? filterParams(f.filter) : [])]);
  return parseAudit(await apiRequest(`/v1/admin/audit?${q.toString()}`, token));
}
export const apiNotes = async (token: string, tenantId: string) => parseNotes(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/notes?limit=50`, token));
export const apiAddNote = async (token: string, tenantId: string, body: string) => void (await post(token, `/v1/admin/businesses/${enc(tenantId)}/notes`, { body }));
export type NewTicket = { tenantId: string; subject: string; channel: "phone" | "whatsapp" | "chat" | "email"; priority: "urgent" | "high" | "normal" };
export async function apiNewTicket(token: string, t: NewTicket): Promise<string> {
  const got = rec(await post(token, "/v1/admin/support/tickets", { tenant_id: t.tenantId, subject: t.subject, channel: t.channel, priority: t.priority }), "ticket");
  return str(got.id, "ticket.id", 60);
}
export const CHANNELS = ["phone", "whatsapp", "email", "chat"] as const;
export const PRIORITIES = ["normal", "high", "urgent"] as const;

// ---- the made-up sample (mock) ----
export function sampleAlertsJson(now: Date, all: boolean) {
  const ago = (h: number) => new Date(now.getTime() - h * 3_600_000).toISOString();
  const items = [
    { id: "a0a0a0a0-0000-4000-8000-000000000001", kind: "wallet_low", severity: "warn", title: "A business is running low on credits", detail: "Sample Silks: ₹40 left", created_at: ago(2), acknowledged: false },
    { id: "a0a0a0a0-0000-4000-8000-000000000002", kind: "webhook_failing", severity: "over", title: "A business's webhook keeps failing", detail: "Sample Bricks: 12 deliveries failed in 7 days", created_at: ago(9), acknowledged: false },
    { id: "a0a0a0a0-0000-4000-8000-000000000003", kind: "google_cap", severity: "warn", title: "Google Maps use is at 80% of the free monthly cap", detail: null, created_at: ago(30), acknowledged: true },
  ];
  return { items: all ? items : items.filter((a) => !a.acknowledged) };
}
export function sampleHookFailuresJson(now: Date) {
  return { items: [{ tenant_id: "00000000-0000-4000-8000-000000000002", business_name: "Sample Bricks", endpoint_id: "e1", failing_since: new Date(now.getTime() - 2 * 86_400_000).toISOString(), events: ["lead.created", "call.ended"], dead_7d: 12, last_error: "connect ETIMEDOUT", last_status_code: null }] };
}
export function sampleAuditJson(now: Date) {
  const ago = (m: number) => new Date(now.getTime() - m * 60_000).toISOString();
  return {
    items: [
      { id: "b0b0b0b0-0000-4000-8000-000000000001", at: ago(5), staff: { id: "s1", name: "Gowtham" }, action: "access", tenant_id: "00000000-0000-4000-8000-000000000001", scope: "profile", reason_code: "support_ticket", reason_text: null, target_kind: "business", target_id: null, customer_visible: true },
      { id: "b0b0b0b0-0000-4000-8000-000000000002", at: ago(40), staff: { id: "s2", name: "Anu S." }, action: "reply", tenant_id: "00000000-0000-4000-8000-000000000002", scope: null, reason_code: null, reason_text: null, target_kind: "ticket", target_id: "t-42", customer_visible: false },
      { id: "b0b0b0b0-0000-4000-8000-000000000003", at: ago(90), staff: { id: "s1", name: "Gowtham" }, action: "goodwill_credit", tenant_id: "00000000-0000-4000-8000-000000000003", scope: null, reason_code: "billing_dispute", reason_text: "Charged twice for one call", target_kind: "wallet", target_id: null, customer_visible: true },
    ],
    next_cursor: null,
  };
}
export function sampleNotesJson(now: Date) {
  return { items: [{ id: "d0d0d0d0-0000-4000-8000-000000000001", at: new Date(now.getTime() - 86_400_000).toISOString(), staff: { id: "s1", name: "Gowtham" }, body: "Owner prefers Telugu and calls after 11 am." }] };
}
