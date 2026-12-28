"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { correctCall, hangUpCall, placeTestCall, type Correction } from "@/lib/api/calls";
import { answerRefusal, type CallsNow, type RefusalAnswer } from "@/lib/api/refusal";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { fmtDay } from "@/lib/jobs/result";
import { goalProblem, isTestLanguage, isTestNumberId, isTestTone, type GoalProblem } from "@/lib/calls/test-call";
import { cleanIntroduce, introduceProblem, parseIntroduceAs, type IntroduceAs, type IntroduceProblem } from "@/lib/talk-training/introduce";
import { appV4, designV6, testCallScreens, testCallTone } from "@/lib/screens/flag";

/**
 * The Calls pages' two moves (app v4 part 4, docs/contracts/calls.md):
 * - "Correct it" (Owner, Admin, Sales): the person's own summary, facts and a note for next time. The AI's own summary stays as it was; the latest five notes go into later calls, so a note with a phone number or an e-mail address is refused.
 * - "End call" (Owner, Admin): POST hang-up. Nothing else on a live call is offered yet (Whisper, Take over and Transfer show only once the API has them).
 * The workspace and the call are the ones the page bound; the role is checked here and again by the API.
 */
export type CorrectError = "contact" | "empty" | "forbidden" | "invalid" | "not_available" | "down";
export type CorrectResult = { ok: true; data: Correction } | { ok: false; error: CorrectError };
const CONTACT = /\+?\d[\d\s-]{7,}\d|[^\s@]+@[^\s@]+\.[^\s@]+/;
const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

export async function correctCallAction(tenantId: string, callId: string, input: unknown): Promise<CorrectResult> {
  if (!appV4() && !designV6()) return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId) || !isRec(input)) return { ok: false, error: "invalid" };
  const body: { summary?: string; captured?: Record<string, string>; note?: string } = {};
  if (input.summary !== undefined) {
    if (typeof input.summary !== "string" || input.summary.length > 600) return { ok: false, error: "invalid" };
    body.summary = input.summary.trim();
  }
  if (input.note !== undefined) {
    if (typeof input.note !== "string" || input.note.length > 300) return { ok: false, error: "invalid" };
    if (CONTACT.test(input.note)) return { ok: false, error: "contact" }; // checked again by the API (correction_invalid)
    body.note = input.note.trim();
  }
  if (input.captured !== undefined) {
    if (!isRec(input.captured) || Object.keys(input.captured).length > 30) return { ok: false, error: "invalid" };
    const out: Record<string, string> = {};
    for (const [k, v] of Object.entries(input.captured)) {
      if (!/^[a-z][a-z0-9_]{0,39}$/.test(k) || typeof v !== "string" || v.length > 200) return { ok: false, error: "invalid" };
      if (v.trim() !== "") out[k] = v.trim();
    }
    body.captured = out;
  }
  if (!Object.keys(body).length) return { ok: false, error: "empty" };
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role === "viewer") return { ok: false, error: "forbidden" };
    const data = await correctCall(user.accessToken, tenantId, callId, body);
    revalidatePath(`/app/tenants/${tenantId}/calls/${callId}`);
    return { ok: true, data };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "correction_invalid") return { ok: false, error: "contact" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "empty" };
    }
    return { ok: false, error: "down" };
  }
}

export type HangUpResult = { ok: true } | { ok: false; error: "forbidden" | "not_here" | "not_available" | "down" };
export async function hangUpCallAction(tenantId: string, callId: string): Promise<HangUpResult> {
  if (!appV4() && !designV6()) return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId)) return { ok: false, error: "forbidden" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    await hangUpCall(user.accessToken, tenantId, callId);
    return { ok: true };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "call_not_here" || error.status === 409) return { ok: false, error: "not_here" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
    }
    return { ok: false, error: "down" };
  }
}

/**
 * "Place a test call" (job test-call, C1's PR #434; Owner only, behind TEST_CALL_SCREENS): a REAL call to a number on the deployment's test list, picked by the id of its masked entry. The id and the goal are checked here with the form's own rules before anything is asked,
 * and the role is checked here and again by the API. The answers are closed words: `refused` carries the gate's own `reason` (nothing was dialled), `provider` means the call could not be placed (it may or may not have rung: the
 * Calls list is the record), `off` means this deployment places no calls, `invalid` (a 422, also an id the server no longer knows) asks the screen to read the list again, `down` is anything else. The goal is never logged or kept here.
 */
export type PlaceResult =
  | { ok: true; callId: string }
  | { ok: false; error: "invalid" | "forbidden" | "not_available" | "off" | "provider" | "down" }
  | { ok: false; error: "goal"; problem: GoalProblem }
  | { ok: false; error: "introduce"; problem: IntroduceProblem | null }
  | { ok: false; error: "refused"; reason: string | null }
  /** `409 free_minutes_used_up`: the business's monthly free minutes are used up (owner's own test call only): `minutes` and the day they start again ("1 Dec"), either may be null. */
  | { ok: false; error: "minutes_used"; minutes: number | null; restartsOn: string | null };

export async function placeTestCallAction(tenantId: string, input: unknown): Promise<PlaceResult> {
  if (!appV4() || !testCallScreens()) return { ok: false, error: "not_available" };
  if (!isCanonicalUuid(tenantId) || !isRec(input) || !isTestNumberId(input.toId) || (input.goal !== null && typeof input.goal !== "string") || !isTestLanguage(input.language)) return { ok: false, error: "invalid" };
  const problem = input.goal === null ? null : goalProblem(input.goal); // null is the line check: no goal at all
  if (problem) return { ok: false, error: "goal", problem };
  // the tone (owner, 11 Nov): a closed word; sent only with TEST_CALL_TONE on (the API field does not exist until C1 adds it), otherwise dropped, never forwarded
  if (input.tone !== undefined && input.tone !== null && !isTestTone(input.tone)) return { ok: false, error: "invalid" };
  const tone = testCallTone() && input.goal !== null && isTestTone(input.tone) ? input.tone : null; // (the line check has no tone: its words are fixed)
  // "Introduce as" for this call only (C1, 11 Nov): absent = the saved setting; the same rules as the API's, checked before it is asked
  let introduceAs: IntroduceAs | null = null;
  if (input.introduceAs !== undefined && input.introduceAs !== null) {
    const parsed = parseIntroduceAs(input.introduceAs);
    if (!parsed) return { ok: false, error: "invalid" };
    const why = introduceProblem(parsed);
    if (why) return { ok: false, error: "introduce", problem: why };
    introduceAs = cleanIntroduce(parsed);
  }
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
    const { callId } = await placeTestCall(user.accessToken, tenantId, { toId: input.toId, language: input.goal === null ? "en" : input.language, goal: input.goal === null ? null : input.goal.trim().replace(/\s+/g, " "), ...(introduceAs ? { introduceAs } : {}), ...(tone ? { tone } : {}) });
    revalidatePath(`/app/tenants/${tenantId}/calls`);
    return { ok: true, callId };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "call_not_allowed") return { ok: false, error: "refused", reason: error.reason && /^[a-z_]{1,40}$/.test(error.reason) ? error.reason : null };
      if (error.code === "free_minutes_used_up") return { ok: false, error: "minutes_used", minutes: error.extra?.free?.minutes ?? null, restartsOn: error.extra?.free ? fmtDay(`${error.extra.free.restartsOn}T00:00:00+05:30`) || null : null };
      if (error.code === "call_provider_failed") return { ok: false, error: "provider" };
      if (error.code === "calls_unavailable") return { ok: false, error: "off" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return error.code === "validation_error" && introduceAs ? { ok: false, error: "introduce", problem: null } : { ok: false, error: "invalid" };
    }
    return { ok: false, error: "down" };
  }
}

/**
 * "They asked not to be called" / "No, calls are fine" on the call's page (C1 refusal_to_check, 27 Dec 2026; Owner and Admin, the API checks again). `asked` puts the number on the do-not-call list: the web asks once more before it sends.
 */
export type RefusalActionResult = { ok: true; answer: RefusalAnswer; onDoNotCall: boolean | null; callsNow: CallsNow | null } | { ok: false; error: "forbidden" | "nothing" | "on_list" | "invalid" | "down" };
export async function answerRefusalAction(tenantId: string, callId: string, answer: RefusalAnswer): Promise<RefusalActionResult> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId) || (answer !== "asked" && answer !== "fine")) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    const r = await answerRefusal(user.accessToken, tenantId, callId, answer);
    revalidatePath(`/app/tenants/${tenantId}/calls`);
    revalidatePath(`/app/tenants/${tenantId}`);
    return { ok: true, answer, onDoNotCall: r.onDoNotCall, callsNow: r.callsNow };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.code === "already_on_list") return { ok: false, error: "on_list" };
      if (error.code === "nothing_to_check" || error.status === 404 || error.status === 409) return { ok: false, error: "nothing" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "down" };
  }
}
