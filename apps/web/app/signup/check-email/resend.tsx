"use client";

import { useState, useTransition } from "react";

import { authAlert, authHint, authSubmit } from "@/components/v2/auth/ui";

import type { ResendReply } from "./actions";

/** "Send it again": one button; its answer is one line (sent, wait a little, or could not). Nothing is shown about any address. */
export function ResendButton({ words, resend }: { words: { again: string; sent: string; wait: string; fail: string }; resend: () => Promise<ResendReply> }) {
  const [busy, go] = useTransition();
  const [said, setSaid] = useState<ResendReply | null>(null);
  return (
    <div data-part="resend">
      <button type="button" className={authSubmit} disabled={busy} onClick={() => go(async () => setSaid(await resend().catch((): ResendReply => ({ ok: false, error: "fail" }))))}>
        {words.again}
      </button>
      {said?.ok ? (
        <p role="status" className={authHint}>
          {words.sent}
        </p>
      ) : said ? (
        <p role="alert" className={authAlert}>
          {said.error === "wait" ? words.wait : words.fail}
        </p>
      ) : null}
    </div>
  );
}
