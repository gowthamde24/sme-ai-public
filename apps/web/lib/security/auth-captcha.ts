import { ApiRequestError, apiPublicRequest } from "@/lib/api/client";

import { turnstileSiteKey } from "./turnstile";

/**
 * The CAPTCHA of the sign-in forms (planner, 14 Dec 2026; for the owner's switch "CAPTCHA protection" in Supabase Auth): once Supabase checks a captcha, EVERY e-mail auth call needs one: sign-up, sign-in with a
 * password, the password reset mail and the confirmation resend (Google and Facebook do not). `AUTH_CAPTCHA=on` (run setting) draws the Turnstile box on those four forms from the start and passes its token to Supabase
 * NO LONGER to Supabase (15 Dec 2026): the web checks it itself, see checkAuthToken below. Unset = today (the sign-in box only after failed tries, checked by the web). The order: this web setting first, then
 * the owner's Supabase switch (the way back is the same switch off: Supabase then ignores the token). The widget's secret is the owner's, in Supabase only. A form never waits for the widget: if it did not load
 * (blocked, slow), the press still goes and Supabase's refusal says "reload and try again, or continue with Google".
 */
export function authCaptcha(value: string | undefined = process.env.AUTH_CAPTCHA, key: string | undefined = process.env.TURNSTILE_SITE_KEY): string | null {
  return value === "on" ? turnstileSiteKey(key) : null;
}

/** The field the Turnstile widget adds to the form it is drawn in. */
export const TOKEN_FIELD = "cf-turnstile-response";

/** A token as Supabase takes it, or nothing (an empty or odd value is not sent). */
export const captchaTokenOf = (v: unknown): string | undefined => (typeof v === "string" && v.length >= 10 && v.length <= 4096 && /^[A-Za-z0-9._:-]+$/.test(v) ? v : undefined);

/** Supabase refused for the captcha (no token, a used one, or a failed check). */
export const isCaptchaRefusal = (error: { code?: string; message?: string } | null | undefined): boolean => !!error && (error.code === "captcha_failed" || /captcha/i.test(error.message ?? ""));

/**
 * OUR check of the box on the four account forms (planner, 15 Dec 2026: Supabase's own CAPTCHA broke the scheduler's sign-in and stays OFF). The token is checked ONCE by the API's
 * `POST /v1/public/turnstile/verify` (it holds the Cloudflare secret; the web holds none) and is never passed to Supabase. "refused" = no token, a bad, used or wrong-host one;
 * "unreachable" = the checker could not answer (a 5xx, a 429 for our server's address, a timeout).
 */
export type AuthCheck = "ok" | "refused" | "unreachable";
export type AskCheck = (token: string, ip: string | null) => Promise<AuthCheck>;
const askApi: AskCheck = async (token, ip) => {
  try {
    const out = await apiPublicRequest("/v1/public/turnstile/verify", { method: "POST", body: { token, ...(ip ? { ip } : {}) } });
    // C1 (#1480): 200 {ok:true}; 200 {ok:false} for a bad, used, expired or wrong-host token; 200 {ok:false, unreachable:true} when Cloudflare could not be asked
    const x = typeof out === "object" && out !== null ? (out as { ok?: unknown; unreachable?: unknown }) : {};
    return x.ok === true ? "ok" : x.unreachable === true ? "unreachable" : "refused";
  } catch (error) {
    return error instanceof ApiRequestError && error.status < 500 && error.status !== 429 ? "refused" : "unreachable";
  }
};
export async function checkAuthToken(token: unknown, ip: string | null, ask: AskCheck = askApi): Promise<AuthCheck> {
  const t = captchaTokenOf(token);
  return t ? ask(t, ip) : "refused";
}

/**
 * The rule (planner, 15 Dec 2026): a refused token never passes. When the checker cannot answer, password SIGN-IN goes ahead (logged), so owners and staff are not locked out by a
 * Cloudflare or API blip; sign-up, the password reset mail and the confirmation resend stay closed.
 */
export function authAllowed(check: AuthCheck, form: "login" | "signup" | "forgot" | "resend"): boolean {
  if (check === "ok") return true;
  if (check === "unreachable" && form === "login") {
    console.warn(JSON.stringify({ event: "auth_captcha_unreachable", form, decision: "allowed" }));
    return true;
  }
  return false;
}
