"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { AUTONOMY_LEVELS, putAutonomy, type Autonomy, type AutonomyLevel } from "@/lib/api/autonomy";
import { requireUser } from "@/lib/auth/session";

/**
 * Save "What it may do on its own" (the Owner only; the API asks for the second factor). ONE call changes both stored settings in one transaction. A closed answer: ok, `mfa` (the second factor is missing), `not_saved` (the assistant's
 * settings were never saved: nothing was written), `forbidden`, `invalid`, or `unconfirmed` (the server or the line failed: it may or may not have been saved; the same choice again changes nothing, so pressing again is safe).
 */
export type AutonomyResult = { ok: true; autonomy: Autonomy } | { ok: false; error: "mfa" | "not_saved" | "forbidden" | "invalid" | "unconfirmed" };

export async function saveAutonomyAction(tenantId: string, level: unknown): Promise<AutonomyResult> {
  if (!isCanonicalUuid(tenantId) || !(AUTONOMY_LEVELS as readonly unknown[]).includes(level)) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    const autonomy = await putAutonomy(user.accessToken, tenantId, level as AutonomyLevel);
    revalidatePath(`/app/tenants/${tenantId}/settings/assistant`);
    return { ok: true, autonomy };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required" || error.reason === "mfa_required") return { ok: false, error: "mfa" };
      if ((error.reason ?? error.code) === "not_saved" || error.status === 409) return { ok: false, error: "not_saved" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "unconfirmed" };
  }
}
