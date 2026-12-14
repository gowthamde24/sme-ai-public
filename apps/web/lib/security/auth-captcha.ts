import { turnstileSiteKey } from "./turnstile";

/**
 * The CAPTCHA of the sign-in forms (planner, 14 Dec 2026; for the owner's switch "CAPTCHA protection" in Supabase Auth): once Supabase checks a captcha, EVERY e-mail auth call needs one: sign-up, sign-in with a
 * password, the password reset mail and the confirmation resend (Google and Facebook do not). `AUTH_CAPTCHA=on` (run setting) draws the Turnstile box on those four forms from the start and passes its token to Supabase
 * as `captchaToken`, UNUSED (a token is good for one check: the web never checks it itself here). Unset = today (the sign-in box only after failed tries, checked by the web). The order: this web setting first, then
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
