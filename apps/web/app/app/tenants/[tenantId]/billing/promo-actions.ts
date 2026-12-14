"use server";

import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, apiRequest } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { PROMO_REASONS, type PromoAnswer } from "@/lib/billing/promo";

/**
 * "Have a code?" (owner, 14 Dec 2026; C1's docs/contracts/promo-codes.md): the Owner types a code; `POST /v1/tenants/{t}/billing/promo {code}` adds its free credit or says why not (a closed reason: our words, never the
 * API's). The business comes from the address (bound), never from the form. Then the Billing page shows what happened (`?promo=`). Plain form: no script.
 */
export async function redeemPromoAction(tenantId: string, formData: FormData): Promise<void> {
  if (!isCanonicalUuid(tenantId)) redirect("/app");
  const code = String(formData.get("code") ?? "").toUpperCase().replace(/\s+/g, "").slice(0, 24);
  const back = (answer: PromoAnswer, credit = "") => redirect(`/app/tenants/${tenantId}/billing?${new URLSearchParams({ promo: answer, ...(credit ? { credit } : {}) }).toString()}#promo`);
  if (!/^[A-Z0-9]{1,24}$/.test(code)) back("unknown_code");
  const user = await requireUser();
  let out: unknown;
  try {
    out = await apiRequest(`/v1/tenants/${tenantId}/billing/promo`, user.accessToken, { method: "POST", body: JSON.stringify({ code }) });
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    back(error instanceof ApiRequestError && error.status === 429 ? "too_many_tries" : "failed");
  }
  const r = typeof out === "object" && out !== null ? (out as Record<string, unknown>) : {};
  if (r.redeemed === true) {
    const credit = typeof r.credit_text === "string" && /^[₹0-9.,\s]{1,20}$/.test(r.credit_text) ? r.credit_text : "";
    back(r.replayed === true ? "again" : "ok", credit);
  }
  back(typeof r.reason === "string" && (PROMO_REASONS as readonly string[]).includes(r.reason) ? (r.reason as PromoAnswer) : "failed");
}
