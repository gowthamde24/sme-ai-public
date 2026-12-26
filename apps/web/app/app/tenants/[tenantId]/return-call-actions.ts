"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { changeReturnCall, type Change } from "@/lib/return-call/source";

/** The Owner's switch for the assistant's own call back to a person who hung up. Only the Owner; the answer is shown back from what the API answered, never from what the browser sent. */
export async function setReturnCallAction(tenantId: string, enabled: unknown): Promise<Change> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "forbidden" };
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    const out = await changeReturnCall({ token: user.accessToken, tenantId }, enabled);
    if (out.ok) revalidatePath(`/app/tenants/${tenantId}/settings`);
    return out;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "down" };
  }
}
