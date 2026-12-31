"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiContractError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { connectCalendar, disconnectCalendar, putCalendarSettings, syncCalendarNow, type CalendarStatus } from "@/lib/api/google-calendar";
import { requireUser } from "@/lib/auth/session";
import { googleCalendarScreens } from "@/lib/screens/flag";

/** Closed words a refusal is drawn as (`gcal.err.*`). */
export type CalError = "forbidden" | "mfa" | "not_configured" | "not_connected" | "try_later" | "needs_reconnect" | "unavailable" | "down";
export type CalReply = { ok: true; status: CalendarStatus | null; url?: string } | { ok: false; error: CalError };
const CODES: Record<string, CalError> = { not_configured: "not_configured", google_calendar_not_connected: "not_connected", google_calendar_try_later: "try_later", google_calendar_needs_reconnect: "needs_reconnect", google_calendar_unavailable: "unavailable", google_calendar_secret_unavailable: "unavailable", mfa_required: "mfa" };

/** Connect, settings and disconnect are the Owner's; Sync now is the Owner's and the Admin's. Only while the screen is really on (`mock` changes nothing). */
async function who(tenantId: string, admin: boolean): Promise<{ token: string } | CalError> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || googleCalendarScreens() !== "on") return "forbidden";
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && !(admin && role === "admin")) return "forbidden";
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return "down";
  }
  return { token: user.accessToken };
}
function refused(error: unknown): CalReply {
  if (error instanceof ApiAuthError) redirect("/login");
  if (error instanceof ApiContractError) return { ok: false, error: "down" };
  if (error instanceof ApiRequestError) {
    const word = error.code === "mfa_required" ? "mfa_required" : (error.reason ?? error.code);
    if (CODES[word]) return { ok: false, error: CODES[word] };
    if (error.status === 403) return { ok: false, error: "forbidden" };
    if (error.status === 429) return { ok: false, error: "try_later" };
    if (error.status === 502 || error.status === 503) return { ok: false, error: "unavailable" };
  }
  return { ok: false, error: "down" };
}
const done = (tenantId: string, status: CalendarStatus | null, url?: string): CalReply => {
  revalidatePath(`/app/tenants/${tenantId}/integrations/google-calendar`);
  return { ok: true, status, ...(url ? { url } : {}) };
};
export async function connectCalendarAction(tenantId: string): Promise<CalReply> {
  const g = await who(tenantId, false);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    return { ok: true, status: null, url: await connectCalendar(g.token, tenantId) };
  } catch (error) {
    return refused(error);
  }
}
export async function saveCalendarSettingsAction(tenantId: string, s: { writeEvents: boolean; blockBusy: boolean }): Promise<CalReply> {
  const g = await who(tenantId, false);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    return done(tenantId, await putCalendarSettings(g.token, tenantId, s));
  } catch (error) {
    return refused(error);
  }
}
export async function syncCalendarAction(tenantId: string): Promise<CalReply> {
  const g = await who(tenantId, true);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    return done(tenantId, await syncCalendarNow(g.token, tenantId));
  } catch (error) {
    return refused(error);
  }
}
export async function disconnectCalendarAction(tenantId: string): Promise<CalReply> {
  const g = await who(tenantId, false);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    return done(tenantId, await disconnectCalendar(g.token, tenantId));
  } catch (error) {
    return refused(error);
  }
}
