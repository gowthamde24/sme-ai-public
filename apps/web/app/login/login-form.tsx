"use client";

import Link from "next/link";
import { lazy, Suspense, useActionState, useEffect, useState } from "react";

import { PasswordField } from "@/components/v2/auth/PasswordField";
import { useTokenWait } from "@/components/v2/controls/token-wait";
import { authAlert, authField, authForm, authLabel, authLink, authNotice, authRow, authSubmit } from "@/components/v2/auth/ui";

import { type AuthFormState, signIn } from "./actions";

/** The check box is a chunk of its own, loaded only when it is needed (the sign-in page carries nothing for it otherwise). */
const Turnstile = lazy(() => import("@/components/v2/controls/Turnstile").then((m) => ({ default: m.Turnstile })));

export function LoginForm({ next, notice, turnstile = null, always = false, words = { email: "Email", password: "Password", submit: "Sign in", forgot: "Forgot your password?", showPassword: "Show password", hidePassword: "Hide password" } }: { next: string; notice?: string; /** AUTH_CAPTCHA: the box from the start (Supabase checks every sign-in) */ always?: boolean; /** The form's own words in the person's language (English when not given). */ words?: { email: string; password: string; submit: string; forgot: string; showPassword?: string; hidePassword?: string }; /** The Turnstile site key when the check is on; the box is drawn after three failures in a row. */ turnstile?: string | null }) {
  const [state, action, pending] = useActionState<AuthFormState, FormData>(
    signIn,
    undefined,
  );
  // every sign-out and every lost session comes here without a page load: whatever a page of /app kept in memory for the person is forgotten (the words typed in the chats, lib/chats/typed-store.ts)
  useEffect(() => void window.dispatchEvent(new Event("sme:left")), []);
  const [tries, setTries] = useState(0);
  const box = Boolean(turnstile && (always || state?.check));
  const hold = useTokenWait(box);
  const [lastState, setLastState] = useState(state);
  if (state !== lastState) {
    setLastState(state);
    setTries((n) => n + 1); // a Turnstile token is good for one try: ask for a new one after every answer
  }

  return (
    <form className={authForm} action={action} onSubmit={hold.onSubmit}>
      <input type="hidden" name="next" value={next} />
      {notice && <p role="status" className={authNotice}>{notice}</p>}
      <label htmlFor="email" className={authLabel}>{words.email}</label>
      <input
        id="email"
        className={authField}
        name="email"
        type="email"
        autoComplete="email"
        required
        maxLength={254}
      />
      <label htmlFor="password" className={authLabel}>{words.password}</label>
      <PasswordField
        id="password"
        className={authField}
        name="password"
        showLabel={words.showPassword}
        hideLabel={words.hidePassword}
        autoComplete="current-password"
        required
        maxLength={72}
      />
      {state?.error && (
        <p role="alert" className={authAlert}>
          {state.error}
        </p>
      )}
      {turnstile && box ? (
        <Suspense fallback={<div className="min-h-[65px]" />}>
          <Turnstile siteKey={turnstile} lang="en" onToken={hold.onToken} again={tries} />
        </Suspense>
      ) : null}
      <div className={authRow}>
        <button type="submit" disabled={pending || hold.holding} className={authSubmit}>
          {words.submit}
        </button>
        <Link href="/auth/forgot" className={authLink}>
          {words.forgot}
        </Link>
      </div>
    </form>
  );
}
