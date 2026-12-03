"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { postCallComplaint } from "@/lib/api/call-complaints";
import { whisperCall } from "@/lib/api/calls";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { approveQuote } from "@/lib/api/quotes";
import { requireUser } from "@/lib/auth/session";
import { COMPLAINT_KINDS, type ComplaintAnswer } from "@/lib/calls/complaints";
import { designV6 } from "@/lib/screens/flag";

import { approveMaterialQuoteAction } from "../quotes/material-actions";

/**
 * The two moves of the Calls panel that are new in design system v6 (the others, End call, Correct it and Take over, are the ones the call page already had):
 * - "Approve" on the quote a call left behind (Owner and Admin, second factor, as everywhere): the quote is approved and NOTHING is sent. The words go out only when the owner opens WhatsApp from the approved quote (the quote's own redirect route) and presses send there.
 * - "Whisper" on a live call (Owner and Admin; C1's POST /calls/{id}/whisper): only the assistant hears it, from its next sentence.
 * Every answer is a sentence of ours, chosen by the API's closed status and code; nothing the API or a customer wrote is echoed.
 */
export async function approveCallQuoteAction(tenantId: string, quoteId: string, type: string): Promise<DecisionResult> {
  const t = appT(await getLang());
  if (!designV6() || !isCanonicalUuid(tenantId) || !isCanonicalUuid(quoteId) || (type !== "quote" && type !== "material_quote")) return { ok: false, error: t("today.err.state"), stale: true };
  if (type === "material_quote") {
    const r = await approveMaterialQuoteAction(tenantId, quoteId);
    if (r.ok) {
      revalidatePath(`/app/tenants/${tenantId}/calls`);
      return { ok: true, message: t("calls6.quote.approved.toast") };
    }
    return { ok: false, error: r.error, ...(r.mfa ? { mfa: true } : {}), ...(r.stale ? { stale: true } : {}) };
  }
  const user = await requireUser();
  try {
    await approveQuote(user.accessToken, tenantId, quoteId);
    revalidatePath(`/app/tenants/${tenantId}/calls`);
    return { ok: true, message: t("calls6.quote.approved.toast") };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: t("today.err.mfa"), mfa: true };
      if (error.status === 404 || error.status === 409) return { ok: false, error: t("today.err.state"), stale: true };
      if (error.status === 403) return { ok: false, error: t("today.err.role") };
    }
    return { ok: false, error: t("today.err.generic") };
  }
}

/**
 * `why` of a refused note (422 `whisper_not_accepted` + `reason`, C1 calls.md 2-3 Dec): the API's closed reason, put into six groups the screen has a sentence for. A reason the web does not know (or none) is `other`, the older general sentence.
 * honesty = asks the AI to deny being an AI, to ignore a stop, to keep them on the line, or to hide the recording; price; pressure = threat, pressure, debt; secret = a code, PIN, card or login; scam = claiming to be a bank or an office, a prize, an app or a link; advice = medical or money advice.
 */
const WHISPER_WHY = ["honesty", "price", "pressure", "secret", "scam", "advice", "other"] as const;
export type WhisperWhy = (typeof WHISPER_WHY)[number];
const WHY_OF: Record<string, WhisperWhy> = { honesty_or_consent: "honesty", price: "price", threat: "pressure", pressure: "pressure", debt: "pressure", secret: "secret", credential: "secret", scam: "scam", medical: "advice", money_advice: "advice" };
const whisperWhy = (reason: unknown): WhisperWhy => (typeof reason === "string" && Object.hasOwn(WHY_OF, reason) ? (WHY_OF[reason] as WhisperWhy) : "other");
export type WhisperResult = { ok: true } | { ok: false; error: "forbidden" | "empty" | "not_here" | "not_available" | "down" } | { ok: false; error: "not_accepted"; why: WhisperWhy };
export async function whisperCallAction(tenantId: string, callId: string, text: unknown): Promise<WhisperResult> {
  if (!designV6()) return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId)) return { ok: false, error: "forbidden" };
  const words = typeof text === "string" ? text.trim() : "";
  if (words.length < 1 || words.length > 300) return { ok: false, error: "empty" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    await whisperCall(user.accessToken, tenantId, callId, words);
    return { ok: true };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "whisper_not_accepted") return { ok: false, error: "not_accepted", why: whisperWhy(error.reason) }; // 422: nothing was sent; the closed reason picks the sentence
      if (error.code === "call_not_here" || error.status === 409) return { ok: false, error: "not_here" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 404 || error.status === 405) return { ok: false, error: "not_available" };
    }
    return { ok: false, error: "down" };
  }
}

/**
 * "Report a complaint" on a finished call (Owner and Admin; C1's POST /call-complaints, docs/contracts/call-compliance.md): someone (the person, the phone company, the regulator) complained about calls. The answer says how many are on record
 * in the last ten days: from 3 a warning, from 5 the real outbound calls pause by themselves. This is a WRITE that counts towards that pause, so a failure that may have saved it (a server error, a lost connection) is `unconfirmed`, never "Nothing was changed",
 * and there is no automatic retry (a second press would count twice).
 */
export type ComplaintResult = { ok: true; answer: ComplaintAnswer } | { ok: false; error: "forbidden" | "invalid" | "not_available" | "read_only" | "refused" | "unconfirmed" };
export async function reportComplaintAction(tenantId: string, callId: string, kind: unknown): Promise<ComplaintResult> {
  if (!designV6()) return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId) || !(COMPLAINT_KINDS as readonly unknown[]).includes(kind)) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    const answer = await postCallComplaint(user.accessToken, tenantId, kind as (typeof COMPLAINT_KINDS)[number], callId);
    revalidatePath(`/app/tenants/${tenantId}/calls`);
    return { ok: true, answer };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "workspace_read_only") return { ok: false, error: "read_only" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 404 || error.status === 405) return { ok: false, error: "not_available" };
      if (error.status === 422) return { ok: false, error: "invalid" };
      if (error.status >= 400 && error.status < 500) return { ok: false, error: "refused" };
    }
    return { ok: false, error: "unconfirmed" };
  }
}

