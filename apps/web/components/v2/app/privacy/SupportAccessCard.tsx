"use client";

import * as React from "react";

import type { SupportAccess, SupportAccessResult } from "@/lib/api/support-access";

import { btnQuiet } from "../ui";

type Words = Record<string, string | undefined>;
const w = (words: Words, k: string, vars: Record<string, string> = {}) => Object.entries(vars).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), words[k] ?? k);

/**
 * Settings > Privacy, "Support visits" (owner, 15 Dec 2026; C1's admin-console contract): what support may see, and the Owner's switch "Require my OK before support views my account".
 * With it on, "Allow one visit for 30 minutes" says yes to one visit. Both need the second factor (the API asks). Other roles see the sentence only.
 */
export function SupportAccessCard({ words, initial, owner, locale, now, set, approve }: { /** the server's clock (react-hooks/purity: no Date.now() in render) */ now: number; words: Words; initial: SupportAccess | null; owner: boolean; locale: string; set: (on: boolean) => Promise<SupportAccessResult>; approve: () => Promise<SupportAccessResult> }) {
  const [access, setAccess] = React.useState(initial);
  const [busy, setBusy] = React.useState(false);
  const [err, setErr] = React.useState<string | null>(null);
  const run = async (p: Promise<SupportAccessResult>) => {
    setBusy(true);
    setErr(null);
    const r = await p;
    setBusy(false);
    if (r.ok) setAccess(r.access);
    else setErr(w(words, r.error === "step_up" ? "sa.err.stepup" : "sa.err.down"));
  };
  const until = access?.approvedUntil && Date.parse(access.approvedUntil) > now ? new Date(access.approvedUntil).toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" }) : null;
  return (
    <section data-part="support-access" aria-labelledby="sa-title" className="mt-6 border-t border-line pt-4">
      <h2 id="sa-title" className="m-0 text-base font-semibold text-ink">{w(words, "sa.title")}</h2>
      <p className="mt-1 mb-0 text-[15px] text-muted">{w(words, "sa.line")}</p>
      {owner && access ? (
        <div className="mt-3 flex flex-col gap-2">
          <label className="flex min-h-11 items-center gap-3 text-[15px] text-ink">
            <input type="checkbox" checked={access.requireOk} disabled={busy} onChange={(e) => void run(set(e.target.checked))} className="size-5 accent-ink" />
            {w(words, "sa.require")}
          </label>
          {access.requireOk ? (
            <div className="flex flex-col items-start gap-2">
              <p className="m-0 text-sm text-muted">{w(words, "sa.require.on")}</p>
              {until ? (
                <p className="m-0 text-sm font-semibold text-ink" data-part="approved">{w(words, "sa.approved", { time: until })}</p>
              ) : (
                <button type="button" className={btnQuiet} disabled={busy} onClick={() => void run(approve())}>{w(words, "sa.approve")}</button>
              )}
            </div>
          ) : null}
          {err ? <p role="alert" className="m-0 text-sm font-medium text-red-text">{err}</p> : null}
        </div>
      ) : null}
    </section>
  );
}
