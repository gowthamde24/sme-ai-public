"use server";

import { cookies, headers } from "next/headers";

import { clientIp, createSignupLimiter } from "@/lib/auth/signup-limit";
import { openSignupMail, SIGNUP_MAIL_COOKIE } from "@/lib/auth/signup-mail";
import { signupBouncesScreens } from "@/lib/screens/flag";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { authAllowed, authCaptcha, checkAuthToken } from "@/lib/security/auth-captcha";

export type ResendReply = { ok: true } | { ok: false; error: "wait" | "fail" | "check" };

/** Three a time per address and per visitor address in an hour, in this server's memory (the Auth server has its own limit too). */
const perAddress = createSignupLimiter({ maxPerHour: 3 });
const perVisitor = createSignupLimiter({ maxPerHour: 10 });

/**
 * "Send it again": the sign-up confirmation mail once more, to the address this browser signed up with (its own httpOnly cookie, SIGNUP_BOUNCES_SCREENS). No session is needed: the Auth server's resend call takes the address. The answer
 * never says whether an account exists; a person without the cookie gets a refusal that says nothing about any address.
 */
export async function resendConfirmationAction(captcha?: string): Promise<ResendReply> {
  if (signupBouncesScreens() !== "on") return { ok: false, error: "fail" };
  const email = openSignupMail((await cookies()).get(SIGNUP_MAIL_COOKIE)?.value);
  if (!email) return { ok: false, error: "fail" };
  if (!perAddress.allow(`a:${email}`) || !perVisitor.allow(`v:${clientIp(await headers())}`)) return { ok: false, error: "wait" };
  // AUTH_CAPTCHA: WE check the box (a checker that cannot answer keeps it closed)
  if (authCaptcha() && !authAllowed(await checkAuthToken(captcha, clientIp(await headers())), "resend")) return { ok: false, error: "check" };
  try {
    const supabase = await createSupabaseServerClient();
    const { error } = await supabase.auth.resend({ type: "signup", email });
    // the Auth server allows one mail a minute per address: that is "wait a little", not a failure
    if (error) return { ok: false, error: (error as { status?: number }).status === 429 || (error as { code?: string }).code === "over_email_send_rate_limit" ? "wait" : "fail" };
    return { ok: true };
  } catch {
    return { ok: false, error: "fail" };
  }
}
