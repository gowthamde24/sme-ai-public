"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { disableLive, enableLive, liveFailOf, type Live, type LiveFail } from "@/lib/api/developer-live";
import { requireUser } from "@/lib/auth/session";

/**
 * The two moves of the Live access card. Enabling is the OWNER's (the promises are always sent as true: the person ticked every line to get here, and the API refuses with `live_promise_missing` otherwise; the ids are the ones the API listed); switching off is the Owner's or an Admin's.
 * The API asks for the second factor and decides again. The values typed (day, name, hour) are checked for shape here only to refuse nonsense early; the API checks them for real.
 */
async function gate(tenantId: string, owner: boolean): Promise<{ token: string } | LiveFail> {
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "other" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && (owner || role !== "admin")) return { ok: false, error: "forbidden" };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "other" };
  }
  return { token: user.accessToken };
}
const isFail = (v: { token: string } | LiveFail): v is LiveFail => "ok" in v;
const again = (t: string) => revalidatePath(`/app/tenants/${t}/developers`);

export async function enableLiveAction(tenantId: string, input: unknown): Promise<{ ok: true; live: Live } | LiveFail> {
  const g = await gate(tenantId, true);
  if (isFail(g)) return g;
  const i = typeof input === "object" && input !== null ? (input as Record<string, unknown>) : {};
  const contractVersion = typeof i.contractVersion === "string" ? i.contractVersion.trim() : "";
  const declaredOn = typeof i.declaredOn === "string" ? i.declaredOn.trim() : "";
  const operator = typeof i.operator === "string" ? i.operator.replace(/\s+/g, " ").trim() : "";
  const hoursEnd = typeof i.hoursEnd === "string" ? i.hoursEnd.trim() : "";
  const ids = Array.isArray(i.promiseIds) ? i.promiseIds.filter((p): p is string => typeof p === "string" && /^[a-z_]{1,40}$/.test(p)).slice(0, 20) : undefined;
  if (!/^[A-Za-z0-9._-]{1,40}$/.test(contractVersion) || !/^\d{4}-\d{2}-\d{2}$/.test(declaredOn) || operator.length < 2 || operator.length > 120 || !/^(1[0-9]|20):[0-5][0-9]$|^21:00$/.test(hoursEnd)) return { ok: false, error: "invalid" };
  try {
    const live = await enableLive(g.token, tenantId, { contractVersion, declaredOn, operator, hoursEnd }, ids);
    again(tenantId);
    return { ok: true, live };
  } catch (error) {
    return liveFailOf(error);
  }
}
export async function disableLiveAction(tenantId: string): Promise<{ ok: true; live: Live } | LiveFail> {
  const g = await gate(tenantId, false);
  if (isFail(g)) return g;
  try {
    const live = await disableLive(g.token, tenantId);
    again(tenantId);
    return { ok: true, live };
  } catch (error) {
    return liveFailOf(error);
  }
}
