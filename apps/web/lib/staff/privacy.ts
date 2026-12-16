import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, iso, list, oneOf, optIso, optStr, rec, str, uuid, word } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { GRIEVANCE_KINDS, GRIEVANCE_STATUSES, type GrievanceKind, type GrievanceStatus, type GrievanceStep, nextSteps } from "./privacy-words";
import { type Failure, type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * Staff console, "Privacy" (C1's docs/contracts/admin-privacy-requests.md, 16 Dec 2026): the public form's privacy requests and grievances with their 30-day clock, one request (name and contact masked; "Show contact" with a
 * reason), recording a step, the platform's open privacy queues (read only), and removing a person from the waitlist (owner only). Owner and support; finance is refused. Every read of a person's data and every change is in the
 * staff log. Nothing here mails the person or runs a deletion early. Each read may be missing on a server that does not have it yet (404): the page then says "Not available yet". SERVER ONLY.
 */
export type GrievanceRow = { id: string; reference: string; kind: GrievanceKind; status: GrievanceStatus; language: string | null; receivedAt: string; dueAt: string; daysLeft: number; overdue: boolean };
export type GrievancePage = { items: GrievanceRow[]; nextCursor: string | null };
export type GrievanceEvent = { at: string; kind: "opened" | "status"; note: string | null };
export type GrievanceDetail = GrievanceRow & { name: string; contact: string; details: string; closedAt: string | null; resolutionNote: string | null; events: GrievanceEvent[] };
export type GrievanceStepDone = { id: string; reference: string; status: GrievanceStatus; dueAt: string; daysLeft: number; closedAt: string | null; changed: boolean };
export type WorkspaceGrievance = { id: string; tenantId: string; businessName: string; kind: GrievanceKind; status: GrievanceStatus; receivedAt: string; dueAt: string; daysLeft: number; overdue: boolean };
export type Deletion = { id: string; kind: "account" | "workspace"; status: "scheduled" | "blocked"; tenantId: string | null; businessName: string | null; requestedAt: string; executeAfter: string; daysLeft: number; blockedReason: string | null };
export type ExportJob = { id: string; scope: "person" | "workspace"; status: "queued" | "running"; tenantId: string | null; requestedAt: string };
export type Erasure = { id: string; scope: string; status: string; tenantId: string; businessName: string; requestedAt: string; executeAfter: string };
export type PrivacyQueue = { grievances: GrievanceRow[]; workspaceGrievances: WorkspaceGrievance[]; deletions: Deletion[]; exports: ExportJob[]; erasures: Erasure[]; counts: Record<string, number> };
export type GrievanceFilter = "open" | "overdue" | "all";
export const GRIEVANCE_FILTERS: readonly GrievanceFilter[] = ["open", "overdue", "all"];
/** A refusal, as the page and its forms say it: the console's words, plus 409 step_not_possible. */
export type PrivacyFailure = Failure | "step_not_possible";
export type PrivacyResult<T> = { ok: true; data: T } | { ok: false; failure: PrivacyFailure; ref?: string };

const days = (v: unknown, what: string) => int(v, what, -100_000, 100_000);

function row(raw: unknown): GrievanceRow {
  const x = rec(raw, "grievance");
  return {
    id: uuid(x.id, "id"),
    reference: str(x.reference, "reference", 40),
    kind: oneOf(x.kind, GRIEVANCE_KINDS, "kind"),
    status: oneOf(x.status, GRIEVANCE_STATUSES, "status"),
    language: optStr(x.language, "language", 12),
    receivedAt: iso(x.received_at, "received_at"),
    dueAt: iso(x.due_at, "due_at"),
    daysLeft: days(x.days_left, "days_left"),
    overdue: bool(x.overdue, "overdue"),
  };
}
export function parseGrievancePage(raw: unknown): GrievancePage {
  const x = rec(raw, "grievances");
  return { items: list(x.items, "items", 100).map(row), nextCursor: optStr(x.next_cursor, "next_cursor", 400) };
}
/** One request: the detail read (masked, with its history) or the answer of "Show contact" (in clear, no history). */
export function parseGrievance(raw: unknown, withEvents = true): GrievanceDetail {
  const x = rec(raw, "grievance");
  return {
    ...row(x),
    name: str(x.name, "name", 200),
    contact: str(x.contact, "contact", 200),
    details: str(x.details, "details", 8000),
    closedAt: optIso(x.closed_at, "closed_at"),
    resolutionNote: optStr(x.resolution_note, "resolution_note", 1000),
    events: withEvents
      ? list(x.events, "events", 500).map((e) => {
          const y = rec(e, "event");
          return { at: iso(y.at, "event at"), kind: oneOf(y.kind, ["opened", "status"] as const, "event kind"), note: optStr(y.note, "event note", 1000) };
        })
      : [],
  };
}
export function parseGrievanceStep(raw: unknown): GrievanceStepDone {
  const x = rec(raw, "step");
  return { id: uuid(x.id, "id"), reference: str(x.reference, "reference", 40), status: oneOf(x.status, GRIEVANCE_STATUSES, "status"), dueAt: iso(x.due_at, "due_at"), daysLeft: days(x.days_left, "days_left"), closedAt: optIso(x.closed_at, "closed_at"), changed: bool(x.changed, "changed") };
}
export function parsePrivacyQueue(raw: unknown): PrivacyQueue {
  const x = rec(raw, "privacy queues");
  const counts = rec(x.counts, "counts");
  return {
    grievances: list(x.grievances, "grievances", 200).map(row),
    workspaceGrievances: list(x.workspace_grievances, "workspace_grievances", 200).map((r) => {
      const y = rec(r, "workspace grievance");
      return { id: uuid(y.id, "id"), tenantId: uuid(y.tenant_id, "tenant_id"), businessName: str(y.business_name, "business_name", 200), kind: oneOf(y.kind, GRIEVANCE_KINDS, "kind"), status: oneOf(y.status, GRIEVANCE_STATUSES, "status"), receivedAt: iso(y.received_at, "received_at"), dueAt: iso(y.due_at, "due_at"), daysLeft: days(y.days_left, "days_left"), overdue: bool(y.overdue, "overdue") };
    }),
    deletions: list(x.deletions, "deletions", 200).map((r) => {
      const y = rec(r, "deletion");
      return { id: uuid(y.id, "id"), kind: oneOf(y.kind, ["account", "workspace"] as const, "deletion kind"), status: oneOf(y.status, ["scheduled", "blocked"] as const, "deletion status"), tenantId: y.tenant_id == null ? null : uuid(y.tenant_id, "tenant_id"), businessName: optStr(y.business_name, "business_name", 200), requestedAt: iso(y.requested_at, "requested_at"), executeAfter: iso(y.execute_after, "execute_after"), daysLeft: days(y.days_left, "days_left"), blockedReason: y.blocked_reason == null ? null : word(y.blocked_reason, "blocked_reason") };
    }),
    exports: list(x.exports, "exports", 200).map((r) => {
      const y = rec(r, "export");
      return { id: uuid(y.id, "id"), scope: oneOf(y.scope, ["person", "workspace"] as const, "export scope"), status: oneOf(y.status, ["queued", "running"] as const, "export status"), tenantId: y.tenant_id == null ? null : uuid(y.tenant_id, "tenant_id"), requestedAt: iso(y.requested_at, "requested_at") };
    }),
    erasures: list(x.erasures, "erasures", 200).map((r) => {
      const y = rec(r, "erasure");
      return { id: uuid(y.id, "id"), scope: word(y.scope, "erasure scope"), status: word(y.status, "erasure status"), tenantId: uuid(y.tenant_id, "tenant_id"), businessName: str(y.business_name, "business_name", 200), requestedAt: iso(y.requested_at, "requested_at"), executeAfter: iso(y.execute_after, "execute_after") };
    }),
    counts: Object.fromEntries(Object.entries(counts).map(([k, n]) => [word(k, "counts"), int(n, `counts.${k}`)])),
  };
}
export function parseRemoved(raw: unknown): { removed: number } {
  return { removed: int(rec(raw, "removed").removed, "removed", 0, 1_000_000) };
}

export const canSeePrivacy = (role: StaffRole) => role === "owner" || role === "support";
export const canRemoveFromWaitlist = (role: StaffRole) => role === "owner";

// ---- the made-up console (STAFF_CONSOLE=mock): the same readers, refusing what the API refuses; it remembers nothing ----
const SAMPLE_IDS = ["7d0c1a2b-0000-4000-8000-000000000001", "7d0c1a2b-0000-4000-8000-000000000002", "7d0c1a2b-0000-4000-8000-000000000003"];
export function sampleGrievancesJson(now: number = Date.now()) {
  const at = (d: number) => new Date(now + d * 86_400_000).toISOString();
  return {
    items: [
      { id: SAMPLE_IDS[0], reference: "GR-2026-000012", kind: "erasure", status: "received", language: "te", received_at: at(-32), due_at: at(-2), days_left: -2, overdue: true },
      { id: SAMPLE_IDS[1], reference: "GR-2026-000015", kind: "access", status: "acknowledged", language: null, received_at: at(-18), due_at: at(12), days_left: 12, overdue: false },
      { id: SAMPLE_IDS[2], reference: "GR-2026-000009", kind: "complaint", status: "resolved", language: "en", received_at: at(-40), due_at: at(-10), days_left: -10, overdue: false },
    ],
    next_cursor: null,
  };
}
function sampleDetailJson(id: string, clear: boolean, now: number) {
  const r = sampleGrievancesJson(now).items.find((x) => x.id === id);
  if (!r) return null;
  const base = { ...r, name: clear ? "Ravi Kumar" : "R••• K••••", contact: clear ? "ravi@example.test" : "r•••@example.test", details: "Please delete everything you have about me from your waitlist.", closed_at: r.status === "resolved" ? r.due_at : null, resolution_note: r.status === "resolved" ? "Answered by e-mail." : null };
  return clear ? base : { ...base, events: [{ at: new Date(now - 3_600_000).toISOString(), kind: "opened", note: null }] };
}
export function samplePrivacyQueueJson(now: number = Date.now()) {
  const at = (d: number) => new Date(now + d * 86_400_000).toISOString();
  const g = sampleGrievancesJson(now).items.filter((x) => x.status !== "resolved");
  return {
    grievances: g,
    workspace_grievances: [{ id: "7d0c1a2b-0000-4000-8000-000000000011", tenant_id: "00000000-0000-4000-8000-000000000002", business_name: "Meenakshi Silks", kind: "correction", status: "received", received_at: at(-3), due_at: at(27), days_left: 27, overdue: false }],
    deletions: [{ id: "7d0c1a2b-0000-4000-8000-000000000021", kind: "account", status: "scheduled", tenant_id: null, business_name: null, requested_at: at(-2), execute_after: at(5), days_left: 5, blocked_reason: null }],
    exports: [],
    erasures: [],
    counts: { grievances_open: g.length, grievances_overdue: 1, workspace_grievances_open: 1, deletions_waiting: 1, exports_running: 0, erasures_open: 0 },
  };
}

const refuse = (): never => {
  throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
};
const notFound = (): never => {
  throw new ApiRequestError(404, "not_found", "Not found.");
};
/** One call, with 409 step_not_possible told apart; everything else as the console says it (an "unavailable" gets its reference in the server log). */
async function run<T>(where: string, call: () => Promise<T>): Promise<PrivacyResult<T>> {
  try {
    return { ok: true, data: await call() };
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 409 && error.code === "step_not_possible") return { ok: false, failure: "step_not_possible" };
    return attempt<T>(() => Promise.reject(error), where);
  }
}
const token = async () => (await requireUser()).accessToken;
const on = () => staffConsole() === "on";

export async function readGrievances(role: StaffRole, filter: GrievanceFilter, cursor: string | null): Promise<Result<GrievancePage>> {
  if (on()) {
    const t = await token();
    const q = new URLSearchParams({ status: filter, limit: "50", ...(cursor ? { cursor } : {}) });
    return attempt(async () => parseGrievancePage(await apiRequest(`/v1/admin/privacy/grievances?${q.toString()}`, t)), "privacy");
  }
  return attempt(async () => {
    if (!canSeePrivacy(role)) refuse();
    const all = sampleGrievancesJson();
    const items = all.items.filter((x) => filter === "all" || (filter === "overdue" ? x.overdue : x.status !== "resolved" && x.status !== "rejected"));
    return parseGrievancePage({ ...all, items });
  }, "privacy");
}

export async function readGrievance(role: StaffRole, id: string): Promise<Result<GrievanceDetail>> {
  if (on()) {
    const t = await token();
    return attempt(async () => parseGrievance(await apiRequest(`/v1/admin/privacy/grievances/${encodeURIComponent(id)}`, t)), "privacy");
  }
  return attempt(async () => {
    if (!canSeePrivacy(role)) refuse();
    return parseGrievance(sampleDetailJson(id, false, Date.now()) ?? notFound());
  }, "privacy");
}

export async function readPrivacyQueue(role: StaffRole): Promise<Result<PrivacyQueue>> {
  if (on()) {
    const t = await token();
    return attempt(async () => parsePrivacyQueue(await apiRequest("/v1/admin/privacy/requests?limit=100", t)), "privacy");
  }
  return attempt(async () => {
    if (!canSeePrivacy(role)) refuse();
    return parsePrivacyQueue(samplePrivacyQueueJson());
  }, "privacy");
}

export async function openGrievance(role: StaffRole, id: string, reason: string): Promise<PrivacyResult<GrievanceDetail>> {
  return run("privacy", async () => {
    if (on()) return parseGrievance(await apiRequest(`/v1/admin/privacy/grievances/${encodeURIComponent(id)}/open`, await token(), { method: "POST", body: JSON.stringify({ reason_text: reason }) }), false);
    if (!canSeePrivacy(role)) refuse();
    return parseGrievance(sampleDetailJson(id, true, Date.now()) ?? notFound(), false);
  });
}

export async function recordGrievanceStep(role: StaffRole, id: string, step: GrievanceStep, note: string | null): Promise<PrivacyResult<GrievanceStepDone>> {
  return run("privacy", async () => {
    if (on()) return parseGrievanceStep(await apiRequest(`/v1/admin/privacy/grievances/${encodeURIComponent(id)}/status`, await token(), { method: "POST", body: JSON.stringify({ status: step, ...(note ? { note } : {}) }) }));
    if (!canSeePrivacy(role)) refuse();
    const r = sampleGrievancesJson().items.find((x) => x.id === id) ?? notFound();
    const same = r.status === step && step !== "resolved" && step !== "rejected";
    if (!same && !nextSteps(r.status as GrievanceStatus).includes(step)) throw new ApiRequestError(409, "step_not_possible", "That step cannot follow the current one.");
    return parseGrievanceStep({ id: r.id, reference: r.reference, status: step, due_at: r.due_at, days_left: r.days_left, closed_at: step === "resolved" || step === "rejected" ? new Date().toISOString() : null, changed: !same });
  });
}

export async function removeFromWaitlist(role: StaffRole, contact: string, reason: string): Promise<PrivacyResult<{ removed: number }>> {
  return run("privacy", async () => {
    if (on()) return parseRemoved(await apiRequest("/v1/admin/privacy/waitlist/remove", await token(), { method: "POST", body: JSON.stringify({ contact, reason_text: reason }) }));
    if (!canRemoveFromWaitlist(role)) refuse();
    return parseRemoved({ removed: contact.includes("@") ? 1 : 0 });
  });
}
