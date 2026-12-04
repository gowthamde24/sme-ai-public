"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { connectInstagram, disconnectInstagram, instagramAccounts, selectInstagramAccount, type InstagramAccount, type InstagramState } from "@/lib/api/instagram";
import { metaConnectHere } from "@/lib/api/meta-connect";
import { requireUser } from "@/lib/auth/session";

export type InstagramReply<T> = { ok: true; data: T } | { ok: false; error: "forbidden" | "mfa" | "down" };

/** Owner and Admin, only while the Connect screens are really on for this workspace (`mock` changes nothing). Each move is this person's own; the API checks again. */
async function move<T>(tenantId: string, run: (token: string) => Promise<T>): Promise<InstagramReply<T>> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "forbidden" };
  try {
    if ((await metaConnectHere(user.accessToken, tenantId)).instagram !== "on") return { ok: false, error: "forbidden" };
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    const data = await run(user.accessToken);
    revalidatePath(`/app/tenants/${tenantId}/integrations`);
    return { ok: true, data };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
    }
    return { ok: false, error: "down" };
  }
}
export async function connectInstagramAction(tenantId: string): Promise<InstagramReply<string>> {
  return move(tenantId, (token) => connectInstagram(token, tenantId));
}
export async function instagramAccountsAction(tenantId: string): Promise<InstagramReply<InstagramAccount[]>> {
  return move(tenantId, (token) => instagramAccounts(token, tenantId));
}
export async function selectInstagramAction(tenantId: string, id: string): Promise<InstagramReply<InstagramState>> {
  return move(tenantId, (token) => selectInstagramAccount(token, tenantId, id));
}
export async function disconnectInstagramAction(tenantId: string): Promise<InstagramReply<InstagramState>> {
  return move(tenantId, (token) => disconnectInstagram(token, tenantId));
}
