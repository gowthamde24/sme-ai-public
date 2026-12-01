/**
 * The address a person just signed up with, kept for ONE hour in an httpOnly cookie of their own browser, only while SIGNUP_BOUNCES_SCREENS is on: so the check-your-e-mail page can offer "Send it again" and read whether the mail was delivered
 * (C1's signup-bounces.md; a person has no session before the e-mail is confirmed). It is never put in an address or a page except as `maskedAddress` (the first letter and the domain), never logged and never sent anywhere but to the
 * Auth server's resend call and C1's public delivery route (the route never echoes it).
 */
export const SIGNUP_MAIL_COOKIE = "sme_signup_mail";
export const SIGNUP_MAIL_MAX_AGE_S = 3600;
const EMAIL = /^[^\s@<>"']{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$/;

/** A plain address, lower case, or null for anything else (a cookie is whatever the browser sent). */
export function readSignupMail(raw: string | undefined | null): string | null {
  const v = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  return v.length <= 254 && EMAIL.test(v) ? v : null;
}
/** "r••••@gmail.com": the first letter and the domain, as the sign-up screens have always shown an address. */
export function maskedAddress(email: string): string {
  const [name, domain] = email.split("@");
  return `${name.slice(0, 1)}••••@${domain}`;
}
export const signupMailCookie = (email: string): { name: string; value: string; options: { httpOnly: true; sameSite: "lax"; secure: boolean; path: string; maxAge: number } } => ({
  name: SIGNUP_MAIL_COOKIE,
  value: email,
  options: { httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", path: "/signup", maxAge: SIGNUP_MAIL_MAX_AGE_S },
});
