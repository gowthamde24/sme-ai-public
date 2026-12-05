"use client";

import * as React from "react";

import { makeT, type Words } from "../words";
import { announce, isSignInTab } from "./sign-in-tab";

const noop = () => () => {};
/**
 * In the tab that got the person back from a sign-in (Google Calendar's page shows the result itself): tells the waiting tab the result (a same-site message with ONLY the tool and connected or one word), says "You can close this tab"
 * when this IS the sign-in tab, and on success tries to close itself (a tab a script opened may be closed by script). In an ordinary tab it adds nothing.
 */
export function SignInDone({ tool, ok, word, words }: { tool: string; ok: boolean; word: string; words?: Words }) {
  const t = makeT(words);
  const tabbed = React.useSyncExternalStore(noop, isSignInTab, () => false);
  React.useEffect(() => {
    if (!isSignInTab()) return;
    announce(ok ? { type: "connected", tool } : { type: "failed", tool, word });
    if (ok) {
      const closing = window.setTimeout(() => window.close(), 600);
      return () => window.clearTimeout(closing);
    }
  }, [tool, ok, word]);
  return tabbed ? <span data-part="sign-in-done"> {t("crm.oauth.closetab")}</span> : null;
}
