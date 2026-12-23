"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { checkNotCustomer, confirmCustomer, markNotCustomer, setNumberUse, unignoreNumber, type NotCustomerCheck, type NotCustomerDone, type NumberUse } from "@/lib/api/whatsapp";
import { requireUser } from "@/lib/auth/session";

/**
 * "Is this a customer?" and "Not a customer" (C1 #1719; owner's decisions, 23 Dec 2026). The API decides who may (Yes: Owner, Admin, Sales; Not a customer, Undo: the Owner; the number's use: Owner, Admin); the screen only hides what it would refuse.
 * Every answer is what the API said really happened, or a closed word. Nothing is sent from here.
 */
/**
 * Closed outcomes (review of #1733). A real refusal of the API (4xx) means nothing happened: forbidden (403), gone (404: the person is no longer here), mfa (the second step), has_business_records / no_number (409),
 * erasure_key_missing (the erase cannot run on this system: contact support), refused (any other 4xx). `unknown` = the answer was lost (a timeout, a 5xx, a dropped line): the press MAY have happened, so the screen never says
 * "nothing was changed"; pressing again with the SAME request id checks it (the API replays a done press).
 */
export type CustomerFail = { ok: false; error: "forbidden" | "gone" | "mfa" | "has_business_records" | "no_number" | "erasure_key_missing" | "refused" | "unknown" };
type Fail = CustomerFail;
const ids = (...v: unknown[]) => v.every((x) => typeof x === "string" && isCanonicalUuid(x));

async function run<T>(work: (token: string) => Promise<T>): Promise<{ ok: true; data: T } | Fail> {
  const user = await requireUser();
  try {
    return { ok: true, data: await work(user.accessToken) };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status >= 400 && error.status < 500) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.code === "erasure_key_missing") return { ok: false, error: "erasure_key_missing" };
      if (error.code === "has_business_records") return { ok: false, error: "has_business_records" };
      if (error.code === "no_number_to_ignore") return { ok: false, error: "no_number" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 404) return { ok: false, error: "gone" };
      return { ok: false, error: "refused" };
    }
    return { ok: false, error: "unknown" };
  }
}

export async function confirmCustomerAction(tenantId: string, leadId: string): Promise<{ ok: true } | Fail> {
  if (!ids(tenantId, leadId)) return { ok: false, error: "refused" };
  const r = await run((t) => confirmCustomer(t, tenantId, leadId));
  if (r.ok) revalidatePath(`/app/tenants/${tenantId}/chats`);
  return r.ok ? { ok: true } : r;
}

export async function checkNotCustomerAction(tenantId: string, leadId: string): Promise<{ ok: true; data: NotCustomerCheck } | Fail> {
  if (!ids(tenantId, leadId)) return { ok: false, error: "refused" };
  return run((t) => checkNotCustomer(t, tenantId, leadId));
}

/** One request id per confirm (the screen makes it when the confirm opens): pressing again after a lost answer replays the same press. */
export async function markNotCustomerAction(tenantId: string, leadId: string, requestId: string): Promise<{ ok: true; data: NotCustomerDone } | Fail> {
  if (!ids(tenantId, leadId, requestId)) return { ok: false, error: "refused" };
  const r = await run((t) => markNotCustomer(t, tenantId, leadId, requestId));
  if (r.ok) revalidatePath(`/app/tenants/${tenantId}/chats`);
  return r;
}

export async function setNumberUseAction(tenantId: string, use: unknown): Promise<{ ok: true; use: NumberUse } | Fail> {
  if (!ids(tenantId) || (use !== "business_only" && use !== "shared")) return { ok: false, error: "refused" };
  const r = await run((t) => setNumberUse(t, tenantId, use));
  if (r.ok) revalidatePath(`/app/tenants/${tenantId}/integrations/whatsapp`);
  return r.ok ? { ok: true, use } : r;
}

export async function unignoreNumberAction(tenantId: string, id: string): Promise<{ ok: true; canSend: boolean } | Fail> {
  if (!ids(tenantId, id)) return { ok: false, error: "refused" };
  const r = await run((t) => unignoreNumber(t, tenantId, id));
  if (r.ok) revalidatePath(`/app/tenants/${tenantId}/integrations/whatsapp`);
  return r.ok ? { ok: true, canSend: r.data.canSend } : r;
}
