"use server";

import { loadStaff } from "@/lib/staff/load";
import { type GrievanceDetail, type GrievanceStepDone, type PrivacyResult, openGrievance, recordGrievanceStep, removeFromWaitlist } from "@/lib/staff/privacy";
import { GRIEVANCE_STEPS } from "@/lib/staff/privacy-words";

/**
 * The Privacy page's three writes (docs/contracts/admin-privacy-requests.md): "Show contact" (a reason, 3 to 300 characters), recording a step (a note of up to 1000 characters, needed to close), and removing a person from the
 * waitlist (owner only; the contact and a reason). Every input is checked here again (the API checks a third time); a refusal comes back as a closed word, never the API's message.
 */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const words = (v: unknown, min: number, max: number): string | null => (typeof v === "string" && v.trim().length >= min && v.trim().length <= max ? v.trim() : null);

async function roleOrFail() {
  const state = await loadStaff();
  return state.ok ? { ok: true as const, role: state.data.overview.role } : { ok: false as const, failure: state.failure };
}

export async function showGrievanceContactAction(id: string, reasonText: string): Promise<PrivacyResult<GrievanceDetail>> {
  if (typeof id !== "string" || !UUID.test(id)) return { ok: false, failure: "invalid" };
  const reason = words(reasonText, 3, 300);
  if (!reason) return { ok: false, failure: "reason_required" };
  const who = await roleOrFail();
  if (!who.ok) return who;
  return openGrievance(who.role, id, reason);
}

export async function grievanceStepAction(id: string, step: string, noteText: string): Promise<PrivacyResult<GrievanceStepDone>> {
  const s = GRIEVANCE_STEPS.find((x) => x === step);
  if (typeof id !== "string" || !UUID.test(id) || !s) return { ok: false, failure: "invalid" };
  const note = typeof noteText === "string" ? noteText.trim() : "";
  if (note.length > 1000 || ((s === "resolved" || s === "rejected") && note.length === 0)) return { ok: false, failure: "invalid" };
  const who = await roleOrFail();
  if (!who.ok) return who;
  return recordGrievanceStep(who.role, id, s, note || null);
}

export async function waitlistRemoveAction(contactText: string, reasonText: string): Promise<PrivacyResult<{ removed: number }>> {
  const contact = words(contactText, 3, 200);
  if (!contact) return { ok: false, failure: "invalid" };
  const reason = words(reasonText, 3, 300);
  if (!reason) return { ok: false, failure: "reason_required" };
  const who = await roleOrFail();
  if (!who.ok) return who;
  if (who.role !== "owner") return { ok: false, failure: "no_access" };
  return removeFromWaitlist(who.role, contact, reason);
}
