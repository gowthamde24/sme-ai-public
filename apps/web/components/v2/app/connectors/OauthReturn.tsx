"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { CrmReturn } from "@/lib/connectors/crm-return";

import { announce, isSignInTab, waitForAck } from "../connect/sign-in-tab";
import { makeT, type Words } from "../words";
import type { ConnectorActions } from "./actions";

const SHORT: Record<string, string> = { zoho_crm: "Zoho", salesforce: "Salesforce", hubspot: "HubSpot", pipedrive: "Pipedrive" };
type Phase = { kind: "saving" } | { kind: "done" } | { kind: "say"; key: string };

/**
 * The line at the top of the Connectors page when Zoho's or Salesforce's sign-in has sent the person back (`?crm=<type>&result=<word>&ticket=<id>`, read by lib/connectors/crm-return.ts). With `ready` it saves the connection with the
 * one-time ticket, then says "<tool> is connected" and refreshes the cards; any other result is said in one plain sentence with the one thing to do. The address is cleaned either way, so a reload never saves twice (the API refuses a
 * used ticket anyway).
 */
export function OauthReturn({ words, back, finish, path, readOnly = false }: { words: Words; back: CrmReturn; finish: ConnectorActions["finish"]; path: string; readOnly?: boolean }) {
  const t = makeT(words);
  const router = useRouter();
  const tool = SHORT[back.connector] ?? back.connector;
  const [phase, setPhase] = React.useState<Phase>(() => (back.result === "ready" && back.ticket && !readOnly ? { kind: "saving" } : { kind: "say", key: back.result === "ready" ? "crm.oauth.error" : `crm.oauth.${back.result}` }));
  const started = React.useRef(false);
  // another tab is WAITING for this (it answered): then this tab says it can be closed and where the first tab is; the session-storage flag copied into a sign-in tab is only a second sign
  const [acked, setAcked] = React.useState(false);
  const flagged = React.useSyncExternalStore(
    () => () => {},
    isSignInTab,
    () => false,
  );
  React.useEffect(() => {
    if (started.current) return;
    started.current = true;
    const tellOthers = (say: Parameters<typeof announce>[0], ok: boolean) => {
      const answer = waitForAck(back.connector); // listen BEFORE telling, so the answer cannot be missed
      announce(say);
      void answer.then((yes) => {
        if (yes) setAcked(true);
        if (ok && (yes || isSignInTab())) window.setTimeout(() => window.close(), 600); // a tab a script opened may be closed by script; if the browser refuses, the sentence below stays
      });
    };
    if (back.result !== "ready" || !back.ticket || readOnly) {
      if (!readOnly) tellOthers({ type: "failed", tool: back.connector, word: back.result === "ready" ? "invalid" : back.result }, false);
      router.replace(path);
      return;
    }
    void finish(back.connector, back.ticket).then((r) => {
      setPhase(r.ok ? { kind: "done" } : { kind: "say", key: r.error === "ticket_invalid" ? "crm.oauth.expired" : `crm.fail.${r.error}` });
      tellOthers(r.ok ? { type: "connected", tool: back.connector } : { type: "failed", tool: back.connector, word: r.error === "ticket_invalid" ? "expired" : `crm_${r.error}` }, r.ok);
      router.replace(path);
      router.refresh();
    });
  }, [back, finish, path, readOnly, router]);
  const tabbed = acked || flagged;
  const text = phase.kind === "saving" ? t("crm.oauth.saving", { tool }) : phase.kind === "done" ? t("crm.oauth.done", { tool }) : t(phase.key as "crm.oauth.error", { tool });
  return (
    <p role="status" aria-live="polite" data-part="oauth-return" data-phase={phase.kind} className="m-0 border-y border-line py-3 text-[15px] font-semibold text-ink">
      {text}
      {tabbed && phase.kind !== "saving" ? ` ${t("crm.oauth.closetab")}` : null}
      {acked && phase.kind === "done" ? ` ${t("crm.oauth.goback")}` : null}
    </p>
  );
}
