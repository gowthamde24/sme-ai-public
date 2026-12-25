"use client";

import { useRouter } from "next/navigation";
import { Suspense, lazy, useState, useTransition } from "react";
import { useTokenWait } from "@/components/v2/controls/token-wait";

import { PasswordField } from "@/components/v2/auth/PasswordField";
import { authAlert, authField, authForm, authHint, authLabel, authRow, authSubmit } from "@/components/v2/auth/ui";
import type { SignUpInput, SignUpResult } from "@/lib/api/signup";

import { MAX_PASSWORD, MIN_PASSWORD } from "@/lib/auth/password-policy";

const Turnstile = lazy(() => import("@/components/v2/controls/Turnstile").then((m) => ({ default: m.Turnstile })));

export type SignUpAction = (input: SignUpInput) => Promise<SignUpResult>;

export type SignUpWords = { email: string; password: string; passwordHint: string; submit: string; errors: Record<string, string>; showPassword?: string; hidePassword?: string };

/**
 * The e-mail way of step 2 (job CL): an address and a password, nothing else. The kind of business comes from step 1 (`businessType`); the name and the business name are not asked (the server derives them, the first
 * checklist step asks the real business name). The terms are not a tick box any more: the page says "By continuing you agree to the Terms and the Privacy Policy" under all three ways in, and `acceptTerms` here is
 * what pressing the button means (the versions shown are recorded, job CF). `action` is the server action `signUp`; a refusal shows the sentence of its error code. Success goes to "check your email".
 */
export function SignUpForm({ action, words, businessType, policyVersions, utm, captcha = null, next }: { /** an invited person: the page of the invitation code comes after the confirmation */ next?: string; /** the Turnstile site key while AUTH_CAPTCHA is on */ captcha?: string | null; action: SignUpAction; words: SignUpWords; businessType: string; policyVersions?: { terms: string; privacy: string }; /** the utm_* tags the person arrived with (the server keeps them only while SIGNUP_SOURCE is on) */ utm?: Record<string, string> | null }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const hold = useTokenWait(Boolean(captcha));
  const [tries, setTries] = useState(0);
  return (
    <form
      className={authForm}
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        setError(null);
        start(async () => {
          try {
            const token = await hold.wait(); // the box may not have its token yet (a fast press): wait a few seconds for it
            const result = await action({ email: String(form.get("email") ?? "").trim(), password: String(form.get("password") ?? ""), businessType, acceptTerms: true, ...(token ? { captchaToken: token } : {}), marketingOptIn: (document.getElementById("signup-marketing") as HTMLInputElement | null)?.checked === true, ...(policyVersions ? { policyVersions } : {}), ...(utm ? { utm } : {}), ...(next ? { next } : {}) });
            if (result.ok) router.push(`/signup/${result.next}`);
            else {
              setError(words.errors[result.error] ?? words.errors.unknown);
              setTries((n) => n + 1); // a token is good for one try
            }
          } catch {
            setError(words.errors.unknown); // the server could not be reached: nothing was created
            setTries((n) => n + 1);
          }
        });
      }}
    >
      <label htmlFor="signup-email" className={authLabel}>
        {words.email}
      </label>
      <input id="signup-email" className={authField} name="email" type="email" autoComplete="email" required maxLength={254} />
      <label htmlFor="signup-password" className={authLabel}>
        {words.password}
      </label>
      <PasswordField id="signup-password" className={authField} name="password" showLabel={words.showPassword} hideLabel={words.hidePassword} autoComplete="new-password" required minLength={MIN_PASSWORD} maxLength={MAX_PASSWORD} />
      <p className={authHint}>{words.passwordHint}</p>
      {captcha ? (
        <Suspense fallback={<div className="min-h-[65px]" />}>
          <Turnstile siteKey={captcha} lang="en" onToken={hold.onToken} again={tries} />
        </Suspense>
      ) : null}
      {error ? (
        <p role="alert" className={authAlert}>
          {error}
        </p>
      ) : null}
      <div className={authRow}>
        <button type="submit" disabled={pending} className={authSubmit}>
          {words.submit}
        </button>
      </div>
    </form>
  );
}
