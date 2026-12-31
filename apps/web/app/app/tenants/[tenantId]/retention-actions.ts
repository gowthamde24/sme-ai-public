"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { putTextRetention, RETENTION_DAYS, type RetentionDays, type TextRetention } from "@/lib/api/text-retention";
import { requireUser } from "@/lib/auth/session";

/**
 * Save "How long call text is kept" (the Owner only; the API asks for the second factor). `days` null = keep until the workspace is deleted. A closed answer: ok, `mfa` (the second factor is missing), `forbidden`, `invalid`, or `unconfirmed`
 * (the server or the line failed: it may or may not have been saved; the same choice again changes nothing, so pressing again is safe).
 */
export type RetentionResult = { ok: true; retention: TextRetention } | { ok: false; error: "mfa" | "forbidden" | "invalid" | "unconfirmed" };

export async function saveTextRetentionAction(tenantId: string, days: unknown): Promise<RetentionResult> {
  if (!isCanonicalUuid(tenantId) || (days !== null && !(RETENTION_DAYS as readonly unknown[]).includes(days))) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    const retention = await putTextRetention(user.accessToken, tenantId, days as RetentionDays | null);
    revalidatePath(`/app/tenants/${tenantId}/settings/calls`);
    return { ok: true, retention };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required" || error.reason === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "unconfirmed" };
  }
}
