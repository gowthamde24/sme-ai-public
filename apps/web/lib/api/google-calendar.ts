import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bool, oneOf, optIso, rec } from "./shape";

/**
 * Google Calendar two-way sync (C1's docs/contracts/google-calendar.md, built behind a fake Google until the owner makes the OAuth client: `configured:false` and every other route 409 `not_configured`). Connect sends the browser to Google (a full-page
 * navigation), the return comes to the page with `?google_calendar=<result>`. Tokens are never ours to see: the API answers a status and nothing secret. SERVER ONLY, the signed-in person's own token.
 */
export const CAL_STATUSES = ["connected", "needs_reconnect", "not_connected"] as const;
export type CalStatus = (typeof CAL_STATUSES)[number];
export const CAL_ERRORS = ["revoked", "secret_missing", "unavailable", "rate_limited", "forbidden", "not_found", "not_ours", "bad_response", "bad_visit", "no_public_address", "conflict"] as const;
export const CAL_RESULTS = ["connected", "denied", "missing_scope", "expired", "error", "invalid"] as const;
export type CalResult = (typeof CAL_RESULTS)[number];
export type CalendarStatus = { configured: boolean; connected: boolean; status: CalStatus; googleEmail: string | null; writeEvents: boolean; blockBusy: boolean; lastSyncedAt: string | null; lastError: (typeof CAL_ERRORS)[number] | null };

const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/integrations/google-calendar`;
};
export function parseCalendarStatus(raw: unknown): CalendarStatus {
  const x = rec(raw, "google calendar");
  const email = typeof x.google_email === "string" && x.google_email.length <= 254 && /^[^\s@]+@[^\s@]+$/.test(x.google_email) ? x.google_email : null;
  return {
    configured: bool(x.configured, "configured"),
    connected: x.connected === true,
    status: oneOf(x.status, CAL_STATUSES, "status"),
    googleEmail: email,
    writeEvents: x.write_events === true,
    blockBusy: x.block_busy === true,
    lastSyncedAt: optIso(x.last_synced_at, "last_synced_at"),
    lastError: (CAL_ERRORS as readonly unknown[]).includes(x.last_error_code) ? (x.last_error_code as CalendarStatus["lastError"]) : null,
  };
}
/** Only an address at Google's own sign-in is ever followed (the API sends the browser there: a full-page navigation). */
export const googleUrl = (v: unknown): string | null => (typeof v === "string" && v.length <= 2000 && /^https:\/\/accounts\.google\.com\/[A-Za-z0-9/_\-.?=&%+~:]*$/.test(v) ? v : null);
export const getCalendarStatus = async (token: string, tenantId: string): Promise<CalendarStatus> => parseCalendarStatus(await apiRequest(`${base(tenantId)}/status`, token));
export async function connectCalendar(token: string, tenantId: string): Promise<string> {
  const url = googleUrl(rec(await apiRequest(`${base(tenantId)}/connect`, token, { method: "POST" }), "connect").authorize_url);
  if (!url) throw new ApiContractError("authorize_url");
  return url;
}
export const putCalendarSettings = async (token: string, tenantId: string, s: { writeEvents: boolean; blockBusy: boolean }): Promise<CalendarStatus> =>
  parseCalendarStatus(await apiRequest(`${base(tenantId)}/settings`, token, { method: "PUT", body: JSON.stringify({ write_events: s.writeEvents === true, block_busy: s.blockBusy === true }) }));
export const syncCalendarNow = async (token: string, tenantId: string): Promise<CalendarStatus> => parseCalendarStatus(await apiRequest(`${base(tenantId)}/sync-now`, token, { method: "POST" }));
export const disconnectCalendar = async (token: string, tenantId: string): Promise<CalendarStatus> => parseCalendarStatus(await apiRequest(`${base(tenantId)}/disconnect`, token, { method: "POST" }));
