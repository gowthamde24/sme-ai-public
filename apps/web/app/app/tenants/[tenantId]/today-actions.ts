"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { actOnProspects } from "@/lib/api/lead-finder";
import { OUTBOX_LANGUAGES, approveCallRequest, approveOutboxMessage, editOutboxMessage, rejectOutboxMessage, type OutboxLanguage } from "@/lib/api/outbox";
import { markEnquiryDone } from "@/lib/api/enquiry";
import { answerRefusal, type RefusalAnswer } from "@/lib/api/refusal";
import { decideVisitChange, VISIT_DECISIONS, type VisitDecision } from "@/lib/api/visit-changes";
import { dismissTwoStepHeadsUp } from "@/lib/api/today";
import { markPriceAskAnswered } from "@/lib/api/price-asks";
import { markCallHandled } from "@/lib/api/calls";
import { offerStoreVisit } from "@/lib/api/visits";
import { requireUser } from "@/lib/auth/session";

import { customerOf, decidedToast, offeredToast, type Words } from "./today-decisions";

const WORDS_MIN = 2;
const WORDS_MAX = 3000;

/** Every failure becomes ONE sentence of OUR wording, chosen by the API's closed status and code. A rejected session goes to sign-in. */
async function failure(error: unknown, t: Words): Promise<DecisionResult> {
  if (error instanceof ApiAuthError) redirect("/login");
  if (error instanceof ApiRequestError) {
    if (error.code === "mfa_required") return { ok: false, error: t("today.err.mfa"), mfa: true };
    if (error.code === "customer_stopped") return { ok: false, error: t("today.err.stopped"), stale: true };
    if (error.code === "outbox_state" || error.status === 404 || error.status === 409) return { ok: false, error: t("today.err.state"), stale: true };
    if (error.status === 403) return { ok: false, error: t("today.err.role") };
  }
  return { ok: false, error: t("today.err.generic") };
}

async function context(tenantId: string, id: string) {
  const user = await requireUser();
  const t = appT(await getLang());
  return { user, t, valid: isCanonicalUuid(tenantId) && isCanonicalUuid(id) };
}
const refresh = (tenantId: string) => revalidatePath(`/app/tenants/${tenantId}`);

/** Owner or Admin, with the second factor: the words go to the customer through the outbox, which re-checks every rule (stopped, switched off, daily limit) before it sends. */
export async function approveMessageAction(tenantId: string, id: string): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    const { message } = await approveOutboxMessage(user.accessToken, tenantId, id);
    refresh(tenantId);
    return { ok: true, message: decidedToast(message, t) };
  } catch (error) {
    return failure(error, t);
  }
}

/** "Not now": Owner or Admin. The message is blocked (`owner_rejected`) and never sent. */
export async function rejectMessageAction(tenantId: string, id: string): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    const { message } = await rejectOutboxMessage(user.accessToken, tenantId, id);
    refresh(tenantId);
    return { ok: true, message: t("today.toast.rejected", { customer: customerOf(message, t) }) };
  } catch (error) {
    return failure(error, t);
  }
}

/** New words for a message that is still waiting. It stays waiting: nothing is sent by editing. */
export async function editMessageAction(tenantId: string, id: string, text: string): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  const words = typeof text === "string" ? text.trim() : "";
  if (words.length < WORDS_MIN) return { ok: false, error: t("today.err.short") };
  if (words.length > WORDS_MAX) return { ok: false, error: t("today.err.generic") };
  try {
    const message = await editOutboxMessage(user.accessToken, tenantId, id, words);
    return { ok: true, message: t("today.toast.edited"), text: message.text };
  } catch (error) {
    return failure(error, t);
  }
}

/** The Owner only, with the second factor. Approving records the decision; nothing dials. */
export async function approveCallAction(tenantId: string, id: string): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    const request = await approveCallRequest(user.accessToken, tenantId, id);
    refresh(tenantId);
    return { ok: true, message: t("today.toast.callok", { customer: request.customer ?? t("today.customer.unknown") }) };
  } catch (error) {
    return failure(error, t);
  }
}

/**
 * "Offer a store visit": the Owner only, with the second factor. ONE call to the API (job AS): the call request is declined with a fixed note AND the offer message (fixed words, in the language of the
 * request) is made in the outbox, where the send policy decides. The toast says where the offer stands: queued in the outbox, sent, or not sent and why.
 */
export async function offerVisitAction(tenantId: string, id: string, language: OutboxLanguage): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    const offer = await offerStoreVisit(user.accessToken, tenantId, id, (OUTBOX_LANGUAGES as readonly string[]).includes(language) ? language : "en");
    refresh(tenantId);
    return { ok: true, message: offeredToast(offer, t) };
  } catch (error) {
    return failure(error, t);
  }
}

/**
 * A Lead Finder business on its "Needs you" row (owner, 5 Nov), the same as the Prospects page's buttons (`POST /prospects/actions`, Owner, Admin and Sales; the API checks again): Call = the Owner's yes (it becomes ready to call; the
 * row then opens its practice call, which dials nobody), Skip. A business that was decided meanwhile, or is suppressed, answers `prospect_state`: the row is put back and the page read again.
 */
async function prospect(tenantId: string, id: string, action: "skip"): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    const [result] = await actOnProspects(user.accessToken, tenantId, [id], action);
    if (!result?.ok) return { ok: false, error: t("today.err.state"), stale: true };
    refresh(tenantId);
    return { ok: true, message: t("today.toast.prospect.skip") };
  } catch (error) {
    return failure(error, t);
  }
}
export async function skipProspectAction(tenantId: string, id: string): Promise<DecisionResult> {
  return prospect(tenantId, id, "skip");
}

/** "Done" on a caller who asked for a person or agreed a visit (C1 #347, #354): the team called back, the call leaves Needs you. Owner, Admin and Sales (the API checks); `id` is the call's; `also` = the same person's other calls for the same visit time, settled with it (marking one twice changes nothing, so a retry is safe). A call already marked, or another workspace's, puts the card back as out of date. */
export async function callHandledAction(tenantId: string, id: string, also: readonly string[] = []): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid || !Array.isArray(also) || also.length > 50 || !also.every(isCanonicalUuid)) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    const done = await Promise.allSettled([id, ...also].map((x) => markCallHandled(user.accessToken, tenantId, x)));
    const failed = done.find((r) => r.status === "rejected");
    if (failed) throw failed.reason;
    refresh(tenantId);
    return { ok: true, message: t("today.toast.handled") };
  } catch (error) {
    return failure(error, t);
  }
}

/** "Done" on a price question or a promise (C1 `POST /price-asks/{id}/answered`, 15-16 Nov; Owner, Admin and Sales, the API checks): the person answered the customer, the item leaves Today. One that is already answered says the state changed and the page is read again. */
export async function priceAskAnsweredAction(tenantId: string, id: string): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    await markPriceAskAnswered(user.accessToken, tenantId, id);
    refresh(tenantId);
    return { ok: true, message: t("today.toast.handled") };
  } catch (error) {
    return failure(error, t);
  }
}

/** "Done" on "Enquired again" (C1 `POST /leads/{lead_id}/enquiry-done`, #810; Owner, Admin and Sales, the API checks): a person handled it, the item leaves Today. `id` is the LEAD's (the item's target), not the item's own. */
export async function enquiryDoneAction(tenantId: string, id: string): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    await markEnquiryDone(user.accessToken, tenantId, id);
    refresh(tenantId);
    return { ok: true, message: t("today.toast.handled") };
  } catch (error) {
    return failure(error, t);
  }
}

/** "Move the visit" / "Cancel the visit" (accept) or "Leave it" (decline) on a caller's wish (C1 `POST /visit-changes/{id}/decision`, 27 Dec 2026; Owner, Admin, Sales). The API's 409 (the time was taken meanwhile, the shop is closed then, the request is over) is said as "this is not current any more". */
export async function visitChangeAction(tenantId: string, id: string, decision: VisitDecision): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid || !(VISIT_DECISIONS as readonly string[]).includes(decision)) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    await decideVisitChange(user.accessToken, tenantId, id, decision);
    refresh(tenantId);
    return { ok: true, message: t(decision === "accept" ? "today.toast.vc.accepted" : "today.toast.vc.declined") };
  } catch (error) {
    return failure(error, t);
  }
}

/** "They asked not to be called" / "No, calls are fine" on a call where the assistant may have been told not to call again (C1 `POST /calls/{id}/refusal-answer`, Owner and Admin). `id` is the CALL's. Only this item leaves Today. */
export async function refusalAnswerAction(tenantId: string, id: string, answer: RefusalAnswer): Promise<DecisionResult> {
  const { user, t, valid } = await context(tenantId, id);
  if (!valid || (answer !== "asked" && answer !== "fine")) return { ok: false, error: t("today.err.state"), stale: true };
  try {
    const r = await answerRefusal(user.accessToken, tenantId, id, answer);
    refresh(tenantId);
    return { ok: true, message: t(r.callsNow ? (answer === "asked" ? (r.callsNow === "no_number" ? "calls6.refusal.now.asked.no_number" : "calls6.refusal.now.asked.listed") : (`calls6.refusal.now.fine.${r.callsNow}` as const)) : answer === "fine" ? "today.toast.refusal.fine" : r.onDoNotCall === false ? "today.toast.refusal.nolist" : "today.toast.refusal.asked") };
  } catch (error) {
    return failure(error, t);
  }
}

/** "Not now" on the two-step sign-in heads-up (C1 #1357; Owner, the API checks): the item is hidden for 30 days for this person, then it may come back. Safe to repeat. */
export async function twoStepLaterAction(tenantId: string): Promise<DecisionResult> {
  const { user, t } = await context(tenantId, tenantId);
  try {
    await dismissTwoStepHeadsUp(user.accessToken, tenantId);
    refresh(tenantId);
    return { ok: true, message: t("today.toast.twostep") };
  } catch (error) {
    return failure(error, t);
  }
}
