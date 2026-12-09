"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { SignInStatus } from "./SignInStatus";
import { useSignInTab } from "./sign-in-tab";

export type StartTool = (tool: string, variant?: string) => Promise<{ ok: true; url: string } | { ok: false; error: string; step?: string }>;

/**
 * The ONE button of a row that is connected by signing in at the other tool: it asks for that tool's own sign-in address and sends the browser there (a full-page move); the tool sends the person back to this site, which finishes the
 * connection. A refusal is said in one plain sentence under the button (the second step, too many tries, not open yet) and the person may press again. Salesforce has one small tick for a test account.
 */
export function OauthButton({ tool, label, again, variant: offered, words, start, startCalendar }: { tool: string; label: string; again: boolean; /** the one choice the API names for this sign-in (HubSpot `eu`, Salesforce `sandbox`): one small tick */ variant?: string; words: Words; start?: StartTool; /** Google Calendar's own sign-in: a different server action from the CRMs' (both arrive as props: nothing but the actions themselves crosses from the server to this button) */ startCalendar?: () => ReturnType<StartTool> }) {
  const t = makeT(words);
  const variant = offered === "eu" ? undefined : offered; // HubSpot's Europe tick is not offered (owner, 9 Dec 2026); the API still understands it
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [test, setTest] = React.useState(false);
  const signIn = useSignInTab({ tool, onChange: () => router.refresh() });
  // the sign-in opens in a NEW TAB: `begin` opens a blank one inside this click, before anything is awaited
  const go = async () => {
    setBusy(true);
    setProblem(null);
    const r = await signIn.begin(() => (tool === "google_calendar" ? startCalendar?.() : start?.(tool, variant && test ? variant : undefined)) ?? Promise.resolve({ ok: false as const, error: "crm:other" }));
    if (r.ok) return; // the tab (or, if the browser refused one, this page) is on its way to the provider
    setBusy(false);
    const [family, word] = r.error.split(":");
    const sentence = family === "gcal" ? t(`gcal.err.${word}` as "gcal.err.down") : t(`crm.fail.${word}` as "crm.fail.other");
    setProblem(`${sentence}${r.step ? ` (${r.step})` : ""}`);
  };
  const waiting = signIn.phase.kind === "waiting";
  // when the other tab is done (or was closed, or ran out of time) the button may be pressed again
  const free = !busy || (signIn.phase.kind !== "waiting" && signIn.phase.kind !== "idle");
  return (
    <div className="flex shrink-0 flex-col items-end gap-1.5" data-part="oauth-button">
      <button type="button" disabled={(busy && !free) || waiting} onClick={() => void go()} className={`${again ? btnMain : btnQuiet} !min-h-10 whitespace-nowrap px-3.5 text-sm font-bold`} aria-label={`${t("cx.act.connect")}: ${label}`}>
        {t("cx.act.connect")}
      </button>
      {variant && !again ? (
        <label className="flex items-center gap-2 text-sm text-muted">
          <input type="checkbox" checked={test} disabled={busy} onChange={(e) => setTest(e.target.checked)} className="size-4" />
          {t(`crm.oauth.variant.${variant}` as "crm.oauth.variant.eu")}
        </label>
      ) : null}
      <SignInStatus phase={signIn.phase} tool={label} words={words} tabGone={signIn.tabGone} onCancel={() => { signIn.cancel(); setBusy(false); }} />
      {problem ? (
        <p role="alert" className="m-0 max-w-[16rem] text-right text-sm font-semibold text-ink">
          {problem}
        </p>
      ) : null}
    </div>
  );
}
