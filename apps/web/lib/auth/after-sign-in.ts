import { cookies } from "next/headers";

/**
 * Where a person goes after they signed in with Google or confirmed their e-mail, when they came with a purpose: today only the page where an invitation code is entered (an invited employee was pushed into making a shop of
 * their own, 25 Dec 2026). A CLOSED LIST, compared as whole strings: a form field or a cookie can only pick one of these, never name an address, so this cannot be turned into an open redirect. SERVER ONLY.
 */
export const JOIN_PATH = "/app/join";
const ALLOWED: readonly string[] = [JOIN_PATH];
export const AFTER_COOKIE = "sme_after_sign_in";

export const afterSignIn = (v: unknown): string | null => (typeof v === "string" && ALLOWED.includes(v) ? v : null);
/** `next=/app/join` for an address, or an empty string. */
export const afterQuery = (v: unknown): string => (afterSignIn(v) ? `next=${encodeURIComponent(afterSignIn(v)!)}` : "");

/** Kept for an hour in this browser while the person is away at Google or in their mail; anything not on the list forgets an older one. Never throws: without it the person lands on /app, and /setup has the link too. */
export async function rememberAfter(v: unknown): Promise<void> {
  try {
    const jar = await cookies();
    const to = afterSignIn(v);
    if (to) jar.set(AFTER_COOKIE, to, { httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", maxAge: 60 * 60, path: "/" });
    else jar.delete(AFTER_COOKIE);
  } catch {
    // no cookie could be written
  }
}

/** Reads it once and forgets it. */
export async function takeAfter(): Promise<string | null> {
  try {
    const jar = await cookies();
    const to = afterSignIn(jar.get(AFTER_COOKIE)?.value);
    if (to) jar.delete(AFTER_COOKIE);
    return to;
  } catch {
    return null;
  }
}
