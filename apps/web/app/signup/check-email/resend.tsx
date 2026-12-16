"use client";

import { Suspense, lazy, useState, useTransition } from "react";
import { useTokenWait } from "@/components/v2/controls/token-wait";

import { authAlert, authHint, authSubmit } from "@/components/v2/auth/ui";

import type { ResendReply } from "./actions";

const Turnstile = lazy(() => import("@/components/v2/controls/Turnstile").then((m) => ({ default: m.Turnstile })));

/** "Send it again": one button; its answer is one line (sent, wait a little, or could not). Nothing is shown about any address. */
/** `captcha`: the Turnstile site key while AUTH_CAPTCHA is on; its token goes with the press (a fresh one after every answer). */
export function ResendButton({ words, resend, captcha = null }: { words: { again: string; sent: string; wait: string; fail: string; check?: string }; resend: (captcha?: string) => Promise<ResendReply>; captcha?: string | null }) {
  const [busy, go] = useTransition();
  const [said, setSaid] = useState<ResendReply | null>(null);
  const hold = useTokenWait(Boolean(captcha));
  const [tries, setTries] = useState(0);
  return (
    <div data-part="resend">
      {captcha ? (
        <Suspense fallback={<div className="min-h-[65px]" />}>
          <Turnstile siteKey={captcha} lang="en" onToken={hold.onToken} again={tries} />
        </Suspense>
      ) : null}
      <button type="button" className={authSubmit} disabled={busy} onClick={() =>
          go(async () => {
            const token = await hold.wait(); // a fast press: wait a few seconds for the box's token
            setSaid(await resend(token ?? undefined).catch((): ResendReply => ({ ok: false, error: "fail" })));
            setTries((n) => n + 1);
          })
        }>
        {words.again}
      </button>
      {said?.ok ? (
        <p role="status" className={authHint}>
          {words.sent}
        </p>
      ) : said ? (
        <p role="alert" className={authAlert}>
          {said.error === "wait" ? words.wait : said.error === "check" ? (words.check ?? words.fail) : words.fail}
        </p>
      ) : null}
    </div>
  );
}
