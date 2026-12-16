"use client";

import { Suspense, lazy, useActionState, useState } from "react";
import { useTokenWait } from "@/components/v2/controls/token-wait";

import { authAlert, authField, authForm, authLabel, authNotice, authSubmitSolo } from "@/components/v2/auth/ui";
import type { AuthFormState } from "@/lib/auth/form-state";

import { requestPasswordReset } from "./actions";

const Turnstile = lazy(() => import("@/components/v2/controls/Turnstile").then((m) => ({ default: m.Turnstile })));

/** `captcha`: the Turnstile site key while AUTH_CAPTCHA is on (the box sits above the button; a fresh token after every answer). */
export function ForgotForm({ words = { email: "Email", send: "Send the link", sending: "Sending..." }, captcha = null }: { words?: { email: string; send: string; sending: string }; captcha?: string | null }) {
  const [state, action, pending] = useActionState<AuthFormState, FormData>(
    requestPasswordReset,
    undefined,
  );
  const [tries, setTries] = useState(0);
  const hold = useTokenWait(Boolean(captcha));
  const [lastState, setLastState] = useState(state);
  if (state !== lastState) {
    setLastState(state);
    setTries((n) => n + 1); // a token is good for one try: a fresh one after every answer
  }
  return (
    <form className={authForm} action={action} onSubmit={hold.onSubmit}>
      <label htmlFor="email" className={authLabel}>{words.email}</label>
      <input id="email" className={authField} name="email" type="email" autoComplete="email" required maxLength={254} />
      {state?.error && (
        <p role="alert" className={authAlert}>
          {state.error}
        </p>
      )}
      {state?.message && <p role="status" className={authNotice}>{state.message}</p>}
      {captcha ? (
        <Suspense fallback={<div className="min-h-[65px]" />}>
          <Turnstile siteKey={captcha} lang="en" onToken={hold.onToken} again={tries} />
        </Suspense>
      ) : null}
      <button type="submit" disabled={pending || hold.holding} className={authSubmitSolo}>
        {pending || hold.holding ? words.sending : words.send}
      </button>
    </form>
  );
}
