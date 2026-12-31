"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiContractError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { connectProvider, CONNECTABLE, disconnectProvider, setChecklist, testProvider, type ConnectBody } from "@/lib/api/wa-providers";
import { requireUser } from "@/lib/auth/session";
import { waProviderScreens } from "@/lib/screens/flag";

/** The closed words a refusal is drawn as (`wp.err.*`): C1's wa-provider-connectors.md codes, plus our own. Never the provider's own text. */
export type ProviderError = "forbidden" | "mfa" | "invalid" | "down" | "provider_not_available" | "provider_not_connected" | "provider_credentials_rejected" | "provider_plan_too_low" | "provider_rate_limited" | "provider_unavailable" | "template_not_ready" | "test_number_missing";
export type ProviderReply = { ok: true } | { ok: false; error: ProviderError };
const CODES: readonly string[] = ["provider_not_available", "provider_not_connected", "provider_credentials_rejected", "provider_plan_too_low", "provider_rate_limited", "provider_unavailable", "template_not_ready", "test_number_missing"];

/** Owner only (the API also asks for the second factor), and only while the screen is really on (`mock` changes nothing). The key is passed straight on: never kept, logged or returned. */
async function owner(tenantId: string, provider: string): Promise<{ token: string } | ProviderError> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || waProviderScreens() !== "on" || !(CONNECTABLE as readonly string[]).includes(provider)) return "forbidden";
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return "forbidden";
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return "down";
  }
  return { token: user.accessToken };
}
function refused(error: unknown): ProviderReply {
  if (error instanceof ApiAuthError) redirect("/login");
  if (error instanceof ApiContractError) return { ok: false, error: "invalid" };
  if (error instanceof ApiRequestError) {
    const word = error.code === "mfa_required" ? "mfa_required" : (error.reason ?? error.code);
    if (word === "mfa_required") return { ok: false, error: "mfa" };
    if (CODES.includes(word)) return { ok: false, error: word as ProviderError };
    if (error.status === 403) return { ok: false, error: "forbidden" };
    if (error.status === 429) return { ok: false, error: "provider_rate_limited" };
    if (error.status === 422) return { ok: false, error: "invalid" };
  }
  return { ok: false, error: "down" };
}
const done_ = (tenantId: string): ProviderReply => {
  revalidatePath(`/app/tenants/${tenantId}/integrations/whatsapp/providers`);
  return { ok: true };
};
export async function connectProviderAction(tenantId: string, provider: string, body: ConnectBody): Promise<ProviderReply> {
  const g = await owner(tenantId, provider);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    await connectProvider(g.token, tenantId, provider, body);
    return done_(tenantId);
  } catch (error) {
    return refused(error);
  }
}
export async function testProviderAction(tenantId: string, provider: string, template: string, language: string): Promise<ProviderReply> {
  const g = await owner(tenantId, provider);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    await testProvider(g.token, tenantId, provider, template, language);
    return done_(tenantId);
  } catch (error) {
    return refused(error);
  }
}
export async function disconnectProviderAction(tenantId: string, provider: string): Promise<ProviderReply> {
  const g = await owner(tenantId, provider);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    await disconnectProvider(g.token, tenantId, provider);
    return done_(tenantId);
  } catch (error) {
    return refused(error);
  }
}
export async function checklistAction(tenantId: string, provider: string, id: string, done: boolean): Promise<ProviderReply> {
  const g = await owner(tenantId, provider);
  if (typeof g === "string") return { ok: false, error: g };
  try {
    await setChecklist(g.token, tenantId, provider, id, done);
    return done_(tenantId);
  } catch (error) {
    return refused(error);
  }
}
