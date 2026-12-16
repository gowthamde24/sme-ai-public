"use server";

import { loadStaff } from "@/lib/staff/load";
import { type ProviderExpiry, checkExpiry, removeExpiry, setExpiry } from "@/lib/staff/numbers";
import type { Failure, Result } from "@/lib/staff/source";

/**
 * The owner's two writes on "Numbers and channels" (docs/contracts/admin-numbers-channels.md): set (or move) an expiry date, and remove one, each with a reason in the staff log. Checked here again (the API checks a third
 * time); support and finance get "no_access" before anything is sent; a refusal comes back as a closed word.
 */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

async function ownerOrFail(): Promise<{ ok: true } | { ok: false; failure: Failure }> {
  const state = await loadStaff();
  if (!state.ok) return { ok: false, failure: state.failure };
  return state.data.overview.role === "owner" ? { ok: true } : { ok: false, failure: "no_access" };
}

export async function setExpiryAction(form: unknown): Promise<Result<ProviderExpiry>> {
  const input = checkExpiry(form);
  if (!input) return { ok: false, failure: "invalid" };
  const who = await ownerOrFail();
  if (!who.ok) return who;
  return setExpiry("owner", input);
}

export async function removeExpiryAction(id: string, reasonText: string): Promise<Result<{ removed: true }>> {
  if (typeof id !== "string" || !UUID.test(id)) return { ok: false, failure: "invalid" };
  const reason = typeof reasonText === "string" ? reasonText.trim() : "";
  if (reason.length < 3 || reason.length > 300) return { ok: false, failure: "reason_required" };
  const who = await ownerOrFail();
  if (!who.ok) return who;
  return removeExpiry("owner", id, reason);
}
