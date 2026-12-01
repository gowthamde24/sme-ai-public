"use server";

import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { enhanceText, type EnhanceReply } from "@/lib/api/enhance";
import { requireUser } from "@/lib/auth/session";

/** "Make it better" on the business's own words (Owner, Admin; the API checks too). Nothing is saved: the screen shows the rewrite and the person decides. */
export async function enhanceAction(tenantId: string, language: string, text: string): Promise<EnhanceReply> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || typeof language !== "string" || typeof text !== "string") return { ok: false, error: "invalid" };
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    return await enhanceText(user.accessToken, tenantId, language, text);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "down" };
  }
}
