"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { gstShop, rateToBps, type GstResult } from "@/lib/api/prices";
import { requireUser } from "@/lib/auth/session";

export type GstAnswer = "included" | "extra" | "none";
export type GstOut = { ok: true; data: GstResult } | { ok: false; error: "mfa" | "forbidden" | "rate" | "needs_rate" | "invalid" | "down" };

/**
 * The shop's one GST question (C1 #1854): yes = included; no + a rate = GST is added; we do not charge GST = 0 %. `preview` first (nothing is written), then the same answer saved. `replaceAnswered` changes the prices that already have an answer too: only
 * when the person ticked that box. A rate has at most one decimal (12.5 is accepted, 12.25 is refused with `rate`, before the API is asked). Owner only; closed words come back, never the API's text.
 */
export async function gstQuestionAction(tenantId: string, input: { preview: boolean; answer: GstAnswer; rate: string; replaceAnswered: boolean }): Promise<GstOut> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || typeof input?.preview !== "boolean" || !["included", "extra", "none"].includes(input.answer) || typeof input.replaceAnswered !== "boolean") return { ok: false, error: "invalid" };
  let bps: number | null = null;
  if (input.answer === "extra") {
    if (input.rate.trim() === "") return { ok: false, error: "needs_rate" };
    bps = rateToBps(input.rate);
    if (bps === null) return { ok: false, error: "rate" };
  } else if (input.answer === "none") bps = 0;
  else if (input.rate.trim() !== "") {
    // "Yes, included" with a rate (needed for quotes): the rate is kept with the answer; with "also change the ones already answered" it is REQUIRED, so a saved 5 % is never overwritten by nothing
    bps = rateToBps(input.rate);
    if (bps === null) return { ok: false, error: "rate" };
  } else if (input.replaceAnswered) return { ok: false, error: "needs_rate" };
  try {
    const data = await gstShop(user.accessToken, tenantId, { preview: input.preview, gst_included: input.answer === "included" ? true : input.answer === "extra" ? false : null, gst_bps: bps, replace_answered: input.replaceAnswered });
    if (!input.preview) {
      revalidatePath(`/app/tenants/${tenantId}/price-list`);
      revalidatePath(`/app/tenants/${tenantId}/outbox`);
    }
    return { ok: true, data };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 409) return { ok: false, error: "needs_rate" };
      if (error.status === 422) return { ok: false, error: "rate" };
    }
    return { ok: false, error: "down" };
  }
}
