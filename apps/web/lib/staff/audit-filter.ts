/**
 * The staff log's filters (C1's P1 PR-11, #1603): any of a few action words, India days from/to (both included), and the kind of target. Closed words only (`^[a-z_]{2,40}$`), checked here, by the API and by the database;
 * the API is sent a filter key only when it is used, so an older API answers as before. SERVER-SAFE.
 */
export const ACTION_WORD = /^[a-z_]{2,40}$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
export const TARGET_KINDS = ["business", "call", "chat", "invoice", "ticket", "audit", "staff"] as const;
/** The words offered in the list (the staff log's own words, P0 and P1); the address may carry any closed word. */
export const ACTION_CHOICES = [
  "access", "read", "unmask", "pause", "resume", "credit", "debit", "refund", "credit_note", "resend_invoice", "billing_exempt", "limits", "archive", "restore", "real_data", "reset_two_step",
  "staff_invite", "staff_remove", "staff_role", "number_state", "number_renewal", "kyc_reset", "dnc_add",
  "staff_pause", "call_hangup", "key_revoke", "calendar_revoke", "sessions_end", "plan_cancel", "deletion_cancel", "member_remove", "owner_change", "profile_fix", "stock_told", "number_release",
] as const;
export type AuditFilter = { actions: string[]; from: string | null; to: string | null; targetKind: string | null };
export const NO_FILTER: AuditFilter = { actions: [], from: null, to: null, targetKind: null };

const day = (v: unknown): string | null => {
  if (typeof v !== "string" || !DAY.test(v)) return null;
  const d = new Date(`${v}T00:00:00Z`);
  return Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== v ? null : v;
};

/** From the address (`?action=&action=&from=&to=&kind=`); a bad part is dropped, and from after to drops both. */
export function filterOf(q: Record<string, string | string[] | undefined>): AuditFilter {
  const raw = q.action === undefined ? [] : Array.isArray(q.action) ? q.action : [q.action];
  const actions = [...new Set(raw.filter((a) => ACTION_WORD.test(a)))].slice(0, 10);
  let from = day(q.from);
  let to = day(q.to);
  if (from && to && from > to) [from, to] = [null, null];
  const kind = typeof q.kind === "string" && (TARGET_KINDS as readonly string[]).includes(q.kind) ? q.kind : null;
  return { actions, from, to, targetKind: kind };
}

/** The API's own keys, only those in use. */
export function filterParams(f: AuditFilter): [string, string][] {
  return [...f.actions.map((a): [string, string] => ["action", a]), ...(f.from ? [["from", f.from] as [string, string]] : []), ...(f.to ? [["to", f.to] as [string, string]] : []), ...(f.targetKind ? [["target_kind", f.targetKind] as [string, string]] : [])];
}
/** The address's own keys (the page and the CSV link). */
export function addressParams(f: AuditFilter): [string, string][] {
  return [...f.actions.map((a): [string, string] => ["action", a]), ...(f.from ? [["from", f.from] as [string, string]] : []), ...(f.to ? [["to", f.to] as [string, string]] : []), ...(f.targetKind ? [["kind", f.targetKind] as [string, string]] : [])];
}
export const isFiltered = (f: AuditFilter) => f.actions.length > 0 || f.from !== null || f.to !== null || f.targetKind !== null;
