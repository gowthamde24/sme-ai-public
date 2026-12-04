"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiContractError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { putSendSettings, type SendPatch, type SendSettings } from "@/lib/api/send-on-request";
import { requireUser } from "@/lib/auth/session";
import { sendOnRequestScreens } from "@/lib/screens/flag";

export type SendReply = { ok: true; data: SendSettings } | { ok: false; error: "forbidden" | "mfa" | "invalid" | "down" };

/** A switch or the daily limit: the Owner's alone (the API also asks for the second factor), and only while the screen is really on (`mock` changes nothing). */
export async function saveSendOnRequestAction(tenantId: string, patch: SendPatch): Promise<SendReply> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || sendOnRequestScreens() !== "on") return { ok: false, error: "forbidden" };
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    const data = await putSendSettings(user.accessToken, tenantId, patch);
    revalidatePath(`/app/tenants/${tenantId}/integrations/whatsapp/send-on-request`);
    return { ok: true, data };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiContractError) return { ok: false, error: "invalid" };
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "down" };
  }
}
