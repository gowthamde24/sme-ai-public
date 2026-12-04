"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { putLimits } from "@/lib/api/limits";
import { requireUser } from "@/lib/auth/session";
import { checkLimitsPut } from "@/lib/limits/put";
import { appV4 } from "@/lib/screens/flag";

/**
 * Settings > Limits: make a limit TIGHTER (C1's `PUT /limits`; the Owner only; all or nothing; it can only make things safer, so it has no second factor and a press can be repeated without harm). What the browser sent is checked
 * in lib/limits/put.ts; the API decides again whether it is really tighter. Every answer is a closed word with a sentence of ours (the API's text is never shown): `would_loosen` (with the field), `not_saved`, `limits_elsewhere`, `forbidden`.
 * A server error or a lost connection is `unconfirmed`: the change may have been made, so the page is read again and says so.
 */
export type LimitsResult =
  | { ok: true }
  | { ok: false; error: "forbidden" | "invalid" | "not_available" | "would_loosen" | "not_saved" | "limits_elsewhere" | "read_only" | "unconfirmed"; field?: string };

export async function putLimitsAction(tenantId: string, input: unknown): Promise<LimitsResult> {
  if (!appV4()) return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "invalid" };
  const checked = checkLimitsPut(input);
  if (!checked.ok) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    await putLimits(user.accessToken, tenantId, checked.body);
    revalidatePath(`/app/tenants/${tenantId}/settings`);
    return { ok: true };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      const field = typeof error.extra?.fields?.[0] === "string" ? error.extra.fields[0] : undefined;
      if (error.code === "workspace_read_only") return { ok: false, error: "read_only" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 404 || error.status === 405) return { ok: false, error: "not_available" };
      if (error.status === 422 && error.code === "would_loosen") return { ok: false, error: "would_loosen", ...(field ? { field } : {}) };
      if (error.status === 422) return { ok: false, error: "invalid" };
      if (error.status === 409 && error.code === "not_saved") return { ok: false, error: "not_saved" };
      if (error.status === 409 && error.code === "limits_elsewhere") return { ok: false, error: "limits_elsewhere" };
      if (error.status >= 400 && error.status < 500) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "unconfirmed" };
  }
}
