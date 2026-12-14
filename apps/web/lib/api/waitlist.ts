import { ApiContractError, ApiRequestError, apiPublicRequest } from "./client";
import { formProof } from "@/lib/security/turnstile";
import { signupSource } from "@/lib/screens/flag";
import { sourceLine } from "@/lib/site/utm";
import type { WaitlistInput, WaitlistResult } from "@/lib/waitlist/types";

/**
 * The public site's "book a demo / join the waitlist" (job DQ; contract-dpdp.md, section 1), server side only and without a sign-in. The notice version is the one the visitor saw (`GET /v1/privacy/notice`); the API stores the consent,
 * given or not, with it and the time. The same contact again is answered like the first time (the API never says which), so the thank-you is the same.
 */
type Notice = { privacyVersion: string; /** The API checks the check box's token on the form's own route (`form_check: "in_form"`). An API that does not say so, or says "none", is served the old way. */ checkInForm: boolean; /** The API can send Meta's "Lead" event now (`ad_measurement: "meta"`, docs/contracts/ad-measurement.md); absent = never ask, never send. */ adMeasurement: boolean };

function readNotice(json: unknown): Notice {
  const n = typeof json === "object" && json !== null ? (json as Record<string, unknown>) : {};
  const v = n.privacy_version;
  if (typeof v !== "string" || !/^[0-9A-Za-z._-]{1,32}$/.test(v)) throw new ApiContractError("Unexpected /v1/privacy/notice response.");
  return { privacyVersion: v, checkInForm: n.form_check === "in_form", adMeasurement: n.ad_measurement === "meta" };
}

export const getFormNotice = async (): Promise<Notice> => readNotice(await apiPublicRequest("/v1/privacy/notice"));

/** The visitor ticked "Tell Meta that I signed up": what goes in the waitlist post's `ad_measurement` (the API checks every part again and never refuses a sign-up over it). */
export type AdMeasurement = { event_id: string; page_url: string; user_agent: string | null; fbc: string | null; fbp: string | null };
/** What the visitor's browser sent with a form: the check box's token (whatever arrived), the address the web saw, and the ad tick's details when it was ticked. */
export type Visitor = { token: unknown; ip: string | null; ad?: AdMeasurement | null };

export function waitlistBody(v: WaitlistInput, noticeVersion: string, captchaToken: string | null = null, ad: AdMeasurement | null = null): Record<string, unknown> {
  const body: Record<string, unknown> = { name: v.name, business_type: v.businessType, city: v.city, phone: v.phone, email: v.email, language: v.language, marketing_opt_in: v.marketingOptIn, notice_version: noticeVersion, captcha_token: captchaToken };
  // where the visitor came from (SIGNUP_SOURCE): the console's one-line source and the five tags; nothing is sent while the switch is off (the API takes the fields only after C1's change)
  if (v.utm && signupSource()) {
    body.source = sourceLine(v.utm);
    body.utm = v.utm;
  }
  if (ad) {
    // only the parts there are (fbc and fbp may be missing); `consent` is the tick itself
    const field: Record<string, unknown> = { consent: true, event_id: ad.event_id, page_url: ad.page_url };
    if (ad.user_agent) field.user_agent = ad.user_agent;
    if (ad.fbc) field.fbc = ad.fbc;
    if (ad.fbp) field.fbp = ad.fbp;
    body.ad_measurement = field;
  }
  return body;
}

export async function postWaitlist(v: WaitlistInput, visitor: Visitor): Promise<WaitlistResult> {
  try {
    const notice = await getFormNotice();
    const proof = await formProof(visitor.token, visitor.ip, notice.checkInForm);
    if (proof === null) return { ok: false, error: "check" };
    // the tick's details go only to an API that says it can send the event now (rule 2: without it, the field is not sent)
    const body = waitlistBody(v, notice.privacyVersion, proof.captchaToken, notice.adMeasurement ? (visitor.ad ?? null) : null);
    const out = await apiPublicRequest("/v1/public/waitlist", { method: "POST", body });
    const status = typeof out === "object" && out !== null ? (out as Record<string, unknown>).status : null;
    return status === "joined" ? { ok: true, fresh: true } : status === "already_joined" ? { ok: true, fresh: false } : { ok: false, error: "down" };
  } catch (error) {
    if (error instanceof ApiRequestError && (error.status === 429 || error.code === "rate_limited")) return { ok: false, error: "rate" };
    if (error instanceof ApiRequestError && error.code === "captcha_failed") return { ok: false, error: "check" };
    if (error instanceof ApiRequestError && error.status === 422) return { ok: false, error: "invalid" };
    return { ok: false, error: "down" };
  }
}
