"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { isDays, putHandOver, type HandOver } from "@/lib/api/hand-over";
import { requireUser } from "@/lib/auth/session";

export type HandOverError = "forbidden" | "invalid" | "phone" | "own_line" | "not_possible" | "unavailable" | "unconfirmed";
export type HandOverResult = { ok: true; setting: HandOver } | { ok: false; error: HandOverError };

/** Save "When a caller asks for a person" (the Owner only; the API checks again: an Indian mobile, never a number the assistant answers). Every refusal is a closed word; the number is in none of them. */
export async function saveHandOverAction(tenantId: string, input: unknown): Promise<HandOverResult> {
  const v = (typeof input === "object" && input !== null ? input : {}) as Record<string, unknown>;
  const { enabled, phone, days, from, to } = v;
  if (!isCanonicalUuid(tenantId) || typeof enabled !== "boolean" || !(phone === null || (typeof phone === "string" && phone.length <= 20)) || !isDays(days) || !Number.isInteger(from) || !Number.isInteger(to))
    return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    const setting = await putHandOver(user.accessToken, tenantId, { enabled, phone: phone as string | null, days, from: from as number, to: to as number });
    revalidatePath(`/app/tenants/${tenantId}/settings/calls`);
    return { ok: true, setting };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "not_a_mobile") return { ok: false, error: "phone" };
      if (error.code === "own_line") return { ok: false, error: "own_line" };
      if (error.code === "number_not_possible") return { ok: false, error: "not_possible" };
      if (error.code === "hand_over_unavailable") return { ok: false, error: "unavailable" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "unconfirmed" };
  }
}
