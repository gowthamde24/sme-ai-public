"use client";

import * as React from "react";

import { makeT, type Words } from "../words";
import { announce, waitForAck } from "./sign-in-tab";

/**
 * In the tab that got the person back from a sign-in (Google Calendar's page shows the result itself): it ALWAYS tells the waiting tab the result (a same-site message with ONLY the tool and connected or one word), and the waiting tab
 * answers "I am here". Only that answer proves another tab is waiting: then this tab says "You can close this tab" and where the first tab is, and on success tries to close itself (a tab a script opened may be closed by script). With no
 * answer (an ordinary visit, the browser that refused the new tab) it adds nothing.
 */
export function SignInDone({ tool, ok, word, words }: { tool: string; ok: boolean; word: string; words?: Words }) {
  const t = makeT(words);
  const [acked, setAcked] = React.useState(false);
  React.useEffect(() => {
    let closing: number | undefined;
    const answer = waitForAck(tool); // listen BEFORE telling, so the answer cannot be missed
    announce(ok ? { type: "connected", tool } : { type: "failed", tool, word });
    void answer.then((yes) => {
      if (!yes) return;
      setAcked(true);
      if (ok) closing = window.setTimeout(() => window.close(), 600);
    });
    return () => window.clearTimeout(closing);
  }, [tool, ok, word]);
  return acked ? (
    <span data-part="sign-in-done">
      {" "}
      {t("crm.oauth.closetab")} {ok ? t("crm.oauth.goback") : null}
    </span>
  ) : null;
}
