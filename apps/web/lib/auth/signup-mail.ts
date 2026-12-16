import { createCipheriv, createDecipheriv, hkdfSync, randomBytes } from "node:crypto";

/**
 * The address a person just signed up with, kept for ONE hour in an httpOnly cookie of their own browser, only while SIGNUP_BOUNCES_SCREENS is on: so the check-your-e-mail page can offer "Send it again" and read whether the mail was delivered
 * (C1's signup-bounces.md; a person has no session before the e-mail is confirmed). It is never put in an address or a page except as `maskedAddress` (the first letter and the domain), never logged and never sent anywhere but to the
 * Auth server's resend call and C1's public delivery route (the route never echoes it).
 *
 * SEALED (planner, 15 Dec 2026): the cookie is the address and its expiry encrypted and authenticated with AES-256-GCM under a key derived from the server secret SIGNUP_MAIL_KEY, so it can be neither read nor hand-edited (a changed
 * cookie opens to nothing) and the hour is checked inside it, not only by the browser. Production with no key sets and reads NO cookie (the page then has no "Send it again"; it never falls back to a plain one). A local run with no key
 * uses a key made for this process.
 */
export const SIGNUP_MAIL_COOKIE = "sme_signup_mail";
export const SIGNUP_MAIL_MAX_AGE_S = 3600;
const EMAIL = /^[^\s@<>"']{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$/;
const VERSION = "v1";

/** A plain address, lower case, or null for anything else. */
export function readSignupMail(raw: string | undefined | null): string | null {
  const v = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  return v.length <= 254 && EMAIL.test(v) ? v : null;
}
/** "r••••@gmail.com": the first letter and the domain, as the sign-up screens have always shown an address. */
export function maskedAddress(email: string): string {
  const [name, domain] = email.split("@");
  return `${name.slice(0, 1)}••••@${domain}`;
}

let localKey: Buffer | undefined;
/** The cookie's own key: derived (HKDF-SHA256, its own label) from SIGNUP_MAIL_KEY (at least 32 characters); null in production without one. */
export function signupMailKey(secret: string | undefined = process.env.SIGNUP_MAIL_KEY, production: boolean = process.env.NODE_ENV === "production"): Buffer | null {
  const s = (secret ?? "").trim();
  if (s.length >= 32) return Buffer.from(hkdfSync("sha256", s, "", "stack19 sme_signup_mail cookie v1", 32));
  if (production) return null;
  return (localKey ??= randomBytes(32));
}

/** The sealed cookie value for `email`, or null (not an address, or no key in production). */
export function sealSignupMail(email: string, now: number = Date.now(), key: Buffer | null = signupMailKey()): string | null {
  const address = readSignupMail(email);
  if (!address || !key) return null;
  const iv = randomBytes(12);
  const c = createCipheriv("aes-256-gcm", key, iv);
  c.setAAD(Buffer.from(SIGNUP_MAIL_COOKIE));
  const body = Buffer.concat([c.update(`${Math.floor(now / 1000) + SIGNUP_MAIL_MAX_AGE_S}|${address}`, "utf8"), c.final()]);
  return `${VERSION}.${Buffer.concat([iv, body, c.getAuthTag()]).toString("base64url")}`;
}

/** The address inside a sealed cookie, or null: not ours, changed, expired, or no key. */
export function openSignupMail(raw: string | undefined | null, now: number = Date.now(), key: Buffer | null = signupMailKey()): string | null {
  if (!key || typeof raw !== "string" || raw.length > 600 || !raw.startsWith(`${VERSION}.`)) return null;
  const all = Buffer.from(raw.slice(VERSION.length + 1), "base64url");
  if (all.length < 12 + 16 + 3) return null;
  try {
    const d = createDecipheriv("aes-256-gcm", key, all.subarray(0, 12));
    d.setAAD(Buffer.from(SIGNUP_MAIL_COOKIE));
    d.setAuthTag(all.subarray(all.length - 16));
    const text = Buffer.concat([d.update(all.subarray(12, all.length - 16)), d.final()]).toString("utf8");
    const bar = text.indexOf("|");
    const until = Number(text.slice(0, bar));
    if (bar < 1 || !Number.isFinite(until) || until <= now / 1000) return null;
    return readSignupMail(text.slice(bar + 1));
  } catch {
    return null; // changed, or made with another key
  }
}

/** The cookie to set after a sign-up, or null when it cannot be sealed. */
export const signupMailCookie = (email: string, now: number = Date.now()): { name: string; value: string; options: { httpOnly: true; sameSite: "strict"; secure: boolean; path: string; maxAge: number } } | null => {
  const value = sealSignupMail(email, now);
  return value ? { name: SIGNUP_MAIL_COOKIE, value, options: { httpOnly: true, sameSite: "strict", secure: process.env.NODE_ENV === "production", path: "/signup", maxAge: SIGNUP_MAIL_MAX_AGE_S } } : null;
};
