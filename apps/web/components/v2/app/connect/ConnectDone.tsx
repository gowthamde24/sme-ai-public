"use client";

import { Check, X } from "lucide-react";
import * as React from "react";

import { Wordmark } from "@/components/v2/Wordmark";

import { btnMain } from "../ui";
import { makeT, type Words } from "../words";
import type { ConnectorActions } from "../connectors/actions";
import { announce, isSignInTab, waitForAck, type Say } from "./sign-in-tab";

export type Initial = { kind: "saving" } | { kind: "done" } | { kind: "say"; key: string };

/**
 * The small page a sign-in at another tool lands on (`/connect/done`, owner, 5 Dec 2026), outside the app frame: a centred card with the mark, then ONE state: a spinner and "Connecting <Tool>…" while the one-time ticket is saved, a tick and
 * "<Tool> is connected." (and "You can close this tab. Go back to the first tab" once the waiting tab has answered; a plain "Open <brand>" button when nobody is waiting: a same-tab visit), or one plain sentence and "Try again".
 * It tells the waiting tab with a same-site message (the tool and connected or one closed word, never the ticket) and tries to close itself only when that tab answered; the address is cleaned so a reload never saves twice.
 */
export function ConnectDone({ words, brand, tool, connector, ticket, initial, finish, appHref, retryHref, failWord }: { words: Words; brand: string; tool: string; connector: string; ticket: string | null; initial: Initial; finish: ConnectorActions["finish"] | null; appHref: string; retryHref: string; /** the closed word passed to the waiting tab when this visit is a failure */ failWord: string }) {
  const t = makeT(words);
  const [step, setStep] = React.useState<Initial>(initial);
  const [acked, setAcked] = React.useState(false);
  const [settled, setSettled] = React.useState(false); // the waiting tab has had its time to answer
  const started = React.useRef(false);
  const flagged = React.useSyncExternalStore(
    () => () => {},
    isSignInTab,
    () => false,
  );
  React.useEffect(() => {
    if (started.current) return;
    started.current = true;
    const tell = (say: Say, ok: boolean) => {
      const answer = waitForAck(connector); // listen BEFORE telling, so the answer cannot be missed
      announce(say);
      void answer.then((yes) => {
        setSettled(true);
        if (yes) setAcked(true);
        if (ok && (yes || isSignInTab())) window.setTimeout(() => window.close(), 600); // a tab a script opened may be closed by script; if the browser refuses, the sentence stays
      });
    };
    const clean = () => window.history.replaceState(null, "", appHref); // the ticket is not left in the address
    if (initial.kind !== "saving" || !ticket || !finish) {
      tell(initial.kind === "done" ? { type: "connected", tool: connector } : { type: "failed", tool: connector, word: failWord }, initial.kind === "done");
      clean();
      return;
    }
    void finish(connector, ticket).then((r) => {
      setStep(r.ok ? { kind: "done" } : { kind: "say", key: r.error === "ticket_invalid" ? "crm.oauth.expired" : `crm.fail.${r.error}` });
      tell(r.ok ? { type: "connected", tool: connector } : { type: "failed", tool: connector, word: r.error === "ticket_invalid" ? "expired" : `crm_${r.error}` }, r.ok);
      clean();
    });
  }, [appHref, connector, failWord, finish, initial, ticket]);
  const closable = acked || flagged;
  const headline = step.kind === "saving" ? t("crm.oauth.saving", { tool }) : step.kind === "done" ? t("crm.oauth.done", { tool }) : t(step.key as "crm.oauth.error", { tool });
  return (
    <main data-part="connect-done" data-step={step.kind} className="grid min-h-dvh place-items-center p-4">
      <section className="w-full max-w-md rounded-xl border border-line bg-surface px-6 py-8 text-center">
        <div className="flex justify-center">
          <Wordmark />
        </div>
        <div className="mt-8 flex justify-center" aria-hidden="true">
          {step.kind === "saving" ? (
            <span className="round-ok block size-10 animate-spin rounded-full border-4 border-line border-t-brand motion-reduce:animate-none" data-part="spinner" />
          ) : step.kind === "done" ? (
            <span className="round-ok grid size-10 place-items-center rounded-full bg-green-bg text-green-text" data-part="tick">
              <Check className="size-6" strokeWidth={2.5} />
            </span>
          ) : (
            <span className="round-ok grid size-10 place-items-center rounded-full bg-surface-2 text-ink" data-part="cross">
              <X className="size-6" strokeWidth={2.5} />
            </span>
          )}
        </div>
        <h1 role="status" aria-live="polite" className="m-0 mt-5 font-display text-xl font-bold leading-snug text-ink">
          {headline}
        </h1>
        {step.kind === "done" && closable ? (
          <>
            <p className="m-0 mt-3 text-base text-ink">{t("crm.oauth.closetab")}</p>
            {acked ? <p className="m-0 mt-1 text-[15px] text-muted">{t("crm.oauth.goback")}</p> : null}
          </>
        ) : null}
        {step.kind === "done" && !closable && settled ? (
          <a href={appHref} className={`${btnMain} mt-6 no-underline`}>
            {t("cd.open", { brand })}
          </a>
        ) : null}
        {step.kind === "say" ? (
          <a href={retryHref} className={`${btnMain} mt-6 no-underline`}>
            {t("cd.retry")}
          </a>
        ) : null}
      </section>
    </main>
  );
}
