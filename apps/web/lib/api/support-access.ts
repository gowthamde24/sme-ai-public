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
  if (error instanceof ApiRequestError && error.status === 403) return { ok: false, error: error.code === "step_up_required" ? "step_up" : "forbidden" };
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
