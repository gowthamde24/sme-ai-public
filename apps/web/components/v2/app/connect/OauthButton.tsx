"use client";

import * as React from "react";

import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";

export type StartTool = (tool: string, variant?: "sandbox") => Promise<{ ok: true; url: string } | { ok: false; error: string }>;

/**
 * The ONE button of a row that is connected by signing in at the other tool: it asks for that tool's own sign-in address and sends the browser there (a full-page move); the tool sends the person back to this site, which finishes the
 * connection. A refusal is said in one plain sentence under the button (the second step, too many tries, not open yet) and the person may press again. Salesforce has one small tick for a test account.
 */
export function OauthButton({ tool, label, again, words, start }: { tool: string; label: string; again: boolean; words: Words; start: StartTool }) {
  const t = makeT(words);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [test, setTest] = React.useState(false);
  const go = async () => {
    setBusy(true);
    setProblem(null);
    const r = await start(tool, tool === "salesforce" && test ? "sandbox" : undefined);
    if (r.ok) {
      window.location.assign(r.url);
      return;
    }
    setBusy(false);
    const [family, word] = r.error.split(":");
    setProblem(family === "gcal" ? t(`gcal.err.${word}` as "gcal.err.down") : t(`crm.fail.${word}` as "crm.fail.other"));
  };
  return (
    <div className="flex shrink-0 flex-col items-end gap-1.5" data-part="oauth-button">
      <button type="button" disabled={busy} onClick={() => void go()} className={`${again ? btnMain : btnQuiet} !min-h-10 whitespace-nowrap px-3.5 text-sm font-bold`} aria-label={`${t("cx.act.connect")}: ${label}`}>
        {t("cx.act.connect")}
      </button>
      {tool === "salesforce" && !again ? (
        <label className="flex items-center gap-2 text-sm text-muted">
          <input type="checkbox" checked={test} disabled={busy} onChange={(e) => setTest(e.target.checked)} className="size-4" />
          {t("crm.oauth.test")}
        </label>
      ) : null}
      {problem ? (
        <p role="alert" className="m-0 max-w-[16rem] text-right text-sm font-semibold text-ink">
          {problem}
        </p>
      ) : null}
    </div>
  );
}
