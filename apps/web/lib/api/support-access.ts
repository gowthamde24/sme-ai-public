import { ApiAuthError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * "Require my OK before support views my account" (C1's admin-console contract; routes live): `GET /v1/tenants/{t}/support-access` (shop Owner) -> `{require_ok, approved_until}`;
 * `PUT` `{require_ok}` and `POST .../approve` (one visit, 30 minutes) both need the Owner's second factor. SERVER ONLY.
 */
export type SupportAccess = { requireOk: boolean; approvedUntil: string | null };
export type SupportAccessResult = { ok: true; access: SupportAccess } | { ok: false; error: "step_up" | "forbidden" | "down" };

export function parseSupportAccess(json: unknown): SupportAccess | null {
  if (typeof json !== "object" || json === null) return null;
  const x = json as Record<string, unknown>;
  if (typeof x.require_ok !== "boolean") return null;
  const until = typeof x.approved_until === "string" && !Number.isNaN(Date.parse(x.approved_until)) ? x.approved_until : null;
  return { requireOk: x.require_ok, approvedUntil: until };
}

const path = (tenantId: string) => `/v1/tenants/${tenantId}/support-access`;
const failed = (error: unknown): SupportAccessResult => {
  if (error instanceof ApiAuthError) throw error;
  if (error instanceof ApiRequestError && error.status === 403) return { ok: false, error: (error.code === "mfa_required" || error.code === "step_up_required") ? "step_up" : "forbidden" };
  return { ok: false, error: "down" };
};

export async function readSupportAccess(token: string, tenantId: string): Promise<SupportAccess | null> {
  if (!isCanonicalUuid(tenantId)) return null;
  try {
    return parseSupportAccess(await apiRequest(path(tenantId), token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

export async function setRequireOk(token: string, tenantId: string, on: boolean): Promise<SupportAccessResult> {
  try {
    const a = parseSupportAccess(await apiRequest(path(tenantId), token, { method: "PUT", body: JSON.stringify({ require_ok: on }) }));
    return a ? { ok: true, access: a } : { ok: false, error: "down" };
  } catch (error) {
    return failed(error);
  }
}

export async function approveVisit(token: string, tenantId: string): Promise<SupportAccessResult> {
  try {
    const a = parseSupportAccess(await apiRequest(`${path(tenantId)}/approve`, token, { method: "POST", body: "{}" }));
    return a ? { ok: true, access: a } : { ok: false, error: "down" };
  } catch (error) {
    return failed(error);
  }
}

/**
 * Support asks first (C1's docs/contracts/support-visit-requests.md, 16 Dec 2026): while "Require my OK" is on, support sends a REQUEST with a short reason; the Owner allows it (the same 30-minute visit, second factor) or says not now.
 * `GET .../support-access/requests` -> `{items:[{id, reason, requested_at, expires_at}]}` (open ones; never the staff member's name), `POST .../requests/{id}/allow` | `/decline` -> `{decided, require_ok, approved_until?}`. 404 = not open any more.
 */
export type VisitRequest = { id: string; reason: string; requestedAt: string; expiresAt: string };
export type DecideResult = { ok: true; access: SupportAccess } | { ok: false; error: "step_up" | "forbidden" | "gone" | "down" };

const at = (v: unknown): string | null => (typeof v === "string" && v.length <= 40 && !Number.isNaN(Date.parse(v)) ? v : null);
export function parseVisitRequests(json: unknown): VisitRequest[] {
  const items = typeof json === "object" && json !== null && Array.isArray((json as { items?: unknown }).items) ? (json as { items: unknown[] }).items : [];
  const out: VisitRequest[] = [];
  for (const raw of items.slice(0, 5)) {
    if (typeof raw !== "object" || raw === null) continue;
    const r = raw as Record<string, unknown>;
    const requestedAt = at(r.requested_at);
    const expiresAt = at(r.expires_at);
    if (typeof r.id !== "string" || !isCanonicalUuid(r.id) || typeof r.reason !== "string" || r.reason.trim().length === 0 || !requestedAt || !expiresAt) continue;
    out.push({ id: r.id, reason: r.reason.trim().slice(0, 300), requestedAt, expiresAt });
  }
  return out;
}

export async function readVisitRequests(token: string, tenantId: string): Promise<VisitRequest[]> {
  if (!isCanonicalUuid(tenantId)) return [];
  try {
    return parseVisitRequests(await apiRequest(`${path(tenantId)}/requests`, token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return []; // an API without requests yet (404) or a failure: nothing to answer
  }
}

export async function decideVisitRequest(token: string, tenantId: string, id: string, allow: boolean): Promise<DecideResult> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(id)) return { ok: false, error: "down" };
  try {
    const a = parseSupportAccess(await apiRequest(`${path(tenantId)}/requests/${id}/${allow ? "allow" : "decline"}`, token, { method: "POST", body: "{}" }));
    return a ? { ok: true, access: a } : { ok: false, error: "down" };
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return { ok: false, error: "gone" };
    return failed(error);
  }
}
