"use server";

import { cookies, headers } from "next/headers";

import { DEFAULT_BUSINESS_NAME } from "@/lib/packs/signup";

import { rememberAfter } from "@/lib/auth/after-sign-in";
import { clientIp, sharedSignupLimiter } from "@/lib/auth/signup-limit";
import { signupOpen } from "@/lib/launch/launch";
import { signupMailCookie, readSignupMail } from "@/lib/auth/signup-mail";
import { dpdpScreens, signupBouncesScreens, signupSource, signupTicket } from "@/lib/screens/flag";
import { authAllowed, authCaptcha, checkAuthToken } from "@/lib/security/auth-captcha";
import { issueSignupTicket } from "@/lib/security/signup-ticket";
import { createSupabaseServerClient } from "@/lib/supabase/server";

import type { SignUpInput, SignUpResult } from "@/lib/api/signup";

import { runSignUp } from "./signup-logic";

/**
 * Open sign-up (job AD / D2): `signUp({ name, email, password, businessName, acceptTerms })` ->
 * `{ ok: true, next: "check-email" }` (also for an address that already has an account: no enumeration) or
 * `{ ok: false, error: "weak_password" | "terms_required" | "too_many_signups" | "invalid" }`.
 * The logic is in signup-logic.ts; this wrapper only supplies the Auth client, the per-address brake and the caller's address.
 */
export async function signUp(input: SignUpInput): Promise<SignUpResult> {
  if (!(await signupOpen())) return { ok: false, error: "closed" }; // job DH: a forged post to a closed sign-up gets no account and no call to the Auth server
  const supabase = await createSupabaseServerClient();
  // the two-step sign-up (job CL) asks only the kind of business and how to sign in: the name comes from the address, the business is called "My business" until the checklist asks the real name
  const text = (v: unknown): string => (typeof v === "string" ? v.trim() : ""); // a server action's input is whatever the browser sent
  const filled: SignUpInput = {
    ...input,
    name: text(input?.name) || text(input?.email).split("@")[0].slice(0, 100),
    businessName: text(input?.businessName) || DEFAULT_BUSINESS_NAME,
    // the marketing box only counts as exactly true, and only while the consent API is on (job DQ part 2)
    marketingOptIn: input?.marketingOptIn === true && dpdpScreens() !== "off",
    // where the person came from: only while SIGNUP_SOURCE is on (runSignUp checks every tag again)
    utm: signupSource() ? (input?.utm ?? null) : null,
    // never passed to Supabase any more (15 Dec 2026): checked below, by us
    captchaToken: undefined,
  };
  // AUTH_CAPTCHA: WE check the box before anything is created; a checker that cannot answer keeps sign-up closed ("reload and try again, or continue with Google").
  // With SIGNUP_TICKET the API checks the token itself while giving the one-time ticket (one check per single-use token), and Supabase's hook then refuses an e-mail sign-up without it.
  if (authCaptcha()) {
    const ip = clientIp(await headers());
    if (signupTicket()) {
      const got = await issueSignupTicket(input?.captchaToken, text(input?.email), ip);
      if (got.check !== "ok" || !authAllowed(got.check, "signup")) return { ok: false, error: "check" };
      filled.signupTicket = got.ticket;
    } else if (!authAllowed(await checkAuthToken(input?.captchaToken, ip), "signup")) return { ok: false, error: "check" };
  }
  const result = await runSignUp(filled, {
    auth: supabase.auth,
    limiter: sharedSignupLimiter(),
    ip: clientIp(await headers()),
  });
  if (result.ok) await rememberAfter(input?.next); // an invited person: the confirmation link then goes on to the invitation code
  // SIGNUP_BOUNCES_SCREENS: keep the address for an hour in this browser's own cookie, so the check-your-e-mail page can offer "Send it again" (a person has no session before the mail is confirmed)
  const typed = readSignupMail(typeof input?.email === "string" ? input.email : null);
  if (result.ok && typed && signupBouncesScreens() === "on") {
    const c = signupMailCookie(typed); // sealed; null in production without SIGNUP_MAIL_KEY (then no "Send it again")
    if (c) (await cookies()).set(c.name, c.value, c.options);
  }
  return result;
}
