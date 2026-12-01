import { ApiContractError, ApiRequestError, apiPublicRequest } from "./client";
import { formProof } from "@/lib/security/turnstile";
import type { WaitlistInput, WaitlistResult } from "@/lib/waitlist/types";

/**
 * The public site's "book a demo / join the waitlist" (job DQ; contract-dpdp.md, section 1), server side only and without a sign-in. The notice version is the one the visitor saw (`GET /v1/privacy/notice`); the API stores the consent,
 * given or not, with it and the time. The same contact again is answered like the first time (the API never says which), so the thank-you is the same.
 */
type Notice = { privacyVersion: string; /** The API checks the check box's token on the form's own route (`form_check: "in_form"`). An API that does not say so, or says "none", is served the old way. */ checkInForm: boolean };

function readNotice(json: unknown): Notice {
  const n = typeof json === "object" && json !== null ? (json as Record<string, unknown>) : {};
  const v = n.privacy_version;
  if (typeof v !== "string" || !/^[0-9A-Za-z._-]{1,32}$/.test(v)) throw new ApiContractError("Unexpected /v1/privacy/notice response.");
  return { privacyVersion: v, checkInForm: n.form_check === "in_form" };
}

export const getFormNotice = async (): Promise<Notice> => readNotice(await apiPublicRequest("/v1/privacy/notice"));

/** What the visitor's browser sent with a form: the check box's token (whatever arrived) and the address the web saw. */
export type Visitor = { token: unknown; ip: string | null };

export function waitlistBody(v: WaitlistInput, noticeVersion: string, captchaToken: string | null = null): Record<string, unknown> {
  return { name: v.name, business_type: v.businessType, city: v.city, phone: v.phone, email: v.email, language: v.language, marketing_opt_in: v.marketingOptIn, notice_version: noticeVersion, captcha_token: captchaToken };
}

export async function postWaitlist(v: WaitlistInput, visitor: Visitor): Promise<WaitlistResult> {
  try {
    const notice = await getFormNotice();
    const proof = await formProof(visitor.token, visitor.ip, notice.checkInForm);
    if (proof === null) return { ok: false, error: "check" };
    const body = waitlistBody(v, notice.privacyVersion, proof.captchaToken);
    const out = await apiPublicRequest("/v1/public/waitlist", { method: "POST", body });
    const status = typeof out === "object" && out !== null ? (out as Record<string, unknown>).status : null;
    return status === "joined" || status === "already_joined" ? { ok: true } : { ok: false, error: "down" };
  } catch (error) {
    if (error instanceof ApiRequestError && (error.status === 429 || error.code === "rate_limited")) return { ok: false, error: "rate" };
    if (error instanceof ApiRequestError && error.code === "captcha_failed") return { ok: false, error: "check" };
    if (error instanceof ApiRequestError && error.status === 422) return { ok: false, error: "invalid" };
    return { ok: false, error: "down" };
  }
}
