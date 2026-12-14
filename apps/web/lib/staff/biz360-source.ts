import { ApiRequestError } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type CallDetail, type CallRow, type Diagnosis, type Profile360, type TimelineItem, apiCall, apiCalls, apiDiagnosis, apiProfile360, apiTimeline, parseCall, parseCalls, parseDiagnosis, parseProfile360, parseTimeline, sampleCallJson, sampleCallsJson, sampleDiagnosisJson, sampleProfile360Json, sampleTimelineJson } from "./biz360";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/** The business views' reads (owner and support; every one needs the open access, like the support view). The sample refuses what the API refuses. SERVER ONLY. */
const on = () => staffConsole() === "on";
const token = async () => (await requireUser()).accessToken;
function guard(role: StaffRole, access: string) {
  if (role !== "owner" && role !== "support") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
  if (!access.startsWith("mock-access-")) throw new ApiRequestError(403, "access_required", "Open the business first.");
}
type Page<T> = { items: T[]; next: string | null };

export async function readProfile360(role: StaffRole, t: string, access: string): Promise<Result<Profile360>> {
  if (on()) { const k = await token(); return attempt(() => apiProfile360(k, t, access), "360"); }
  return attempt(async () => (guard(role, access), parseProfile360(sampleProfile360Json(new Date()))), "360");
}
export async function readDiagnosis(role: StaffRole, t: string, access: string): Promise<Result<Diagnosis>> {
  if (on()) { const k = await token(); return attempt(() => apiDiagnosis(k, t, access), "diagnosis"); }
  return attempt(async () => (guard(role, access), parseDiagnosis(sampleDiagnosisJson(new Date()))), "diagnosis");
}
export async function readTimeline(role: StaffRole, t: string, access: string, marker: string | null): Promise<Result<Page<TimelineItem>>> {
  if (on()) { const k = await token(); return attempt(() => apiTimeline(k, t, access, marker), "timeline"); }
  return attempt(async () => (guard(role, access), parseTimeline(sampleTimelineJson(new Date()))), "timeline");
}
export async function readCalls(role: StaffRole, t: string, access: string, f: { marker: string | null; state: string | null; direction: string | null }): Promise<Result<Page<CallRow>>> {
  if (on()) { const k = await token(); return attempt(() => apiCalls(k, t, access, f), "calls"); }
  return attempt(async () => (guard(role, access), parseCalls(sampleCallsJson(new Date()))), "calls");
}
export async function readCall(role: StaffRole, t: string, id: string, access: string): Promise<Result<CallDetail>> {
  if (on()) { const k = await token(); return attempt(() => apiCall(k, t, id, access), "call"); }
  return attempt(async () => (guard(role, access), parseCall(sampleCallJson(new Date(), id))), "call");
}
