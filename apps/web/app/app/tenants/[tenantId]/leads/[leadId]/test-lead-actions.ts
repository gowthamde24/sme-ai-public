"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { archiveLead, isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";

export type TestLeadReply = { ok: true } | { ok: false; error: "forbidden" | "down" };

/** "Remove test lead": the Owner's and the Admin's (the API checks too). It archives the lead through the existing route; nothing is deleted, and the person is taken to the Leads list. */
export async function removeTestLeadAction(tenantId: string, leadId: string): Promise<TestLeadReply> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(leadId)) return { ok: false, error: "forbidden" };
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    await archiveLead(user.accessToken, tenantId, leadId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "down" };
  }
  revalidatePath(`/app/tenants/${tenantId}/lead-desk`);
  return { ok: true };
}
