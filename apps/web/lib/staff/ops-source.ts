import { ApiRequestError } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Alert, type AuditPage, type HookFailure, type Note, apiAlerts, apiAudit, apiHookFailures, apiNotes, parseAlerts, parseAudit, parseHookFailures, parseNotes, sampleAlertsJson, sampleAuditJson, sampleHookFailuresJson, sampleNotesJson } from "./ops";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/** The reads of the existing-API screens; the sample refuses what the API refuses (alerts: owner, support and finance; webhook failures, notes: owner and support; the audit log: owner). SERVER ONLY. */
const on = () => staffConsole() === "on";
const token = async () => (await requireUser()).accessToken;
const allow = (role: StaffRole, who: readonly StaffRole[]) => {
  if (!who.includes(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
};
const OS: readonly StaffRole[] = ["owner", "support"];
/** The alert list (public.admin_alerts_list): owner, support and finance. Acknowledging is narrower: `ALERT_ACK`. */
export const ALERT_READ: readonly StaffRole[] = ["owner", "support", "finance"];
/** Who may acknowledge an alert (public.admin_alert_ack today: owner and finance); everyone else sees the list without the button. Support is added in the web release AFTER C1's migration 998390 is live (planner, 18 Dec 2026: no button in production that is known to fail). */
export const ALERT_ACK: readonly StaffRole[] = ["owner", "finance"];
/** The failing webhooks (public.admin_webhook_failures): owner and support. */
export const HOOKS_READ: readonly StaffRole[] = OS;

export async function readAlerts(role: StaffRole, all: boolean): Promise<Result<Alert[]>> {
  if (on()) { const t = await token(); return attempt(() => apiAlerts(t, all), "alerts"); }
  return attempt(async () => (allow(role, ALERT_READ), parseAlerts(sampleAlertsJson(new Date(), all))), "alerts");
}
export async function readHookFailures(role: StaffRole): Promise<Result<HookFailure[]>> {
  if (on()) { const t = await token(); return attempt(() => apiHookFailures(t), "webhooks"); }
  return attempt(async () => (allow(role, HOOKS_READ), parseHookFailures(sampleHookFailuresJson(new Date()))), "webhooks");
}
export async function readAudit(role: StaffRole, f: { tenantId: string | null; staffId: string | null; cursor: string | null }): Promise<Result<AuditPage>> {
  if (on()) { const t = await token(); return attempt(() => apiAudit(t, f), "audit"); }
  return attempt(async () => (allow(role, ["owner"]), parseAudit(sampleAuditJson(new Date()))), "audit");
}
export async function readNotes(role: StaffRole, tenantId: string): Promise<Result<Note[]>> {
  if (on()) { const t = await token(); return attempt(() => apiNotes(t, tenantId), "notes"); }
  return attempt(async () => (allow(role, OS), parseNotes(sampleNotesJson(new Date()))), "notes");
}
