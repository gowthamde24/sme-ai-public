"use server";

import { headers } from "next/headers";

import { authLang, formWords } from "@/i18n/auth";
import { clientIp } from "@/lib/auth/signup-limit";
import type { AuthFormState } from "@/lib/auth/form-state";
import { padTo } from "@/lib/auth/otp";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { TOKEN_FIELD, authAllowed, authCaptcha, checkAuthToken } from "@/lib/security/auth-captcha";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
/** Every outcome of a well-formed request takes at least this long. */
const MIN_MILLISECONDS = 800;

/**
 * Asks for a password-reset e-mail. The answer is the SAME whether or not the address has an account, whether the mail was
 * sent, or whether the Auth server complained (rate limit included): no account enumeration. Responses are also held to a
 * minimum duration, so a fast "no such account" cannot be told from a slow "sent". The link in the mail comes from the
 * project's own template and Site URL (docs/runbooks/hosted-auth-settings.md); no redirect target is taken from the request.
 */
export async function requestPasswordReset(
  _prev: AuthFormState,
  formData: FormData,
): Promise<AuthFormState> {
  const w = formWords(await authLang());
  const started = Date.now();
  const raw = formData.get("email");
  const email = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  if (!EMAIL.test(email) || email.length > 254)
    return { error: w["form.forgot.err"] };
  // AUTH_CAPTCHA: WE check the box before any address is looked up, so saying it reveals nothing; a checker that cannot answer keeps the mail closed
  if (authCaptcha() && !authAllowed(await checkAuthToken(formData.get(TOKEN_FIELD), clientIp(await headers())), "forgot")) return { error: w["form.err.captcha"] };
  try {
    const supabase = await createSupabaseServerClient();
    await supabase.auth.resetPasswordForEmail(email);
  } catch {
    // swallowed on purpose: the outcome must not depend on the address
  }
  await padTo(started, MIN_MILLISECONDS);
  return { message: w["form.forgot.sent"] };
}
