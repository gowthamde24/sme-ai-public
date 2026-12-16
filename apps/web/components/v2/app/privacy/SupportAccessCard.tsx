"use client";

import * as React from "react";

import { BRAND_NAME } from "@/design/brand";
import type { DecideResult, SupportAccess, SupportAccessResult, VisitRequest } from "@/lib/api/support-access";

import { btnQuiet } from "../ui";

type Words = Record<string, string | undefined>;
const w = (words: Words, k: string, vars: Record<string, string> = {}) => Object.entries(vars).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), words[k] ?? k);

/**
 * Settings > Privacy, "Support visits" (owner, 15 Dec 2026; C1's admin-console contract): what support may see, and the Owner's switch "Require my OK before support views my account".
 * With it on, "Allow one visit for 30 minutes" says yes to one visit. Both need the second factor (the API asks). Other roles see the sentence only.
 * Support asks first (C1's support-visit-requests, 16 Dec 2026): an open request shows its reason and when it ends by itself, with "Allow for 30 minutes" (second factor) and "Not now". Today's "support_asks" item opens this card (#support-visits).
 */
export function SupportAccessCard({ words, initial, owner, locale, now, set, approve, requests = [], decide }: { /** the server's clock (react-hooks/purity: no Date.now() in render) */ now: number; words: Words; initial: SupportAccess | null; owner: boolean; locale: string; set: (on: boolean) => Promise<SupportAccessResult>; approve: () => Promise<SupportAccessResult>; /** open requests from support (Owner only) */ requests?: VisitRequest[]; decide?: (id: string, allow: boolean) => Promise<DecideResult> }) {
  const [access, setAccess] = React.useState(initial);
  const [open, setOpen] = React.useState(() => requests.filter((r) => Date.parse(r.expiresAt) > now));
  const [note, setNote] = React.useState<string | null>(null);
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
  const answer = async (r: VisitRequest, allow: boolean) => {
    if (!decide) return;
    setBusy(true);
    setErr(null);
    const out = await decide(r.id, allow);
    setBusy(false);
    if (out.ok) {
      setAccess(out.access);
      setOpen((all) => all.filter((x) => x.id !== r.id));
      setNote(allow ? null : w(words, "sa.req.declined"));
    } else if (out.error === "gone") {
      setOpen((all) => all.filter((x) => x.id !== r.id));
      setNote(w(words, "sa.req.gone"));
    } else setErr(w(words, out.error === "step_up" ? "sa.err.stepup" : "sa.err.down"));
  };
  const time = (iso: string) => new Date(iso).toLocaleString(locale, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });
  const until = access?.approvedUntil && Date.parse(access.approvedUntil) > now ? new Date(access.approvedUntil).toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" }) : null;
  return (
    <section id="support-visits" data-part="support-access" aria-labelledby="sa-title" className="mt-6 scroll-mt-20 border-t border-line pt-4">
      <h2 id="sa-title" className="m-0 text-base font-semibold text-ink">{w(words, "sa.title")}</h2>
      <p className="mt-1 mb-0 text-[15px] text-muted">{w(words, "sa.line")}</p>
      {owner && access ? (
        <div className="mt-3 flex flex-col gap-2">
          <label className="flex min-h-11 items-center gap-3 text-[15px] text-ink">
            <input type="checkbox" checked={access.requireOk} disabled={busy} onChange={(e) => void run(set(e.target.checked))} className="size-5 accent-ink" />
            {w(words, "sa.require")}
          </label>
          {access.requireOk && open.length > 0 && decide ? (
            <ul className="m-0 flex list-none flex-col gap-2 p-0" aria-label={w(words, "sa.req.title", { brand: BRAND_NAME })}>
              {open.map((r) => (
                <li key={r.id} data-part="visit-request" className="rounded-lg border border-amber-text bg-amber-bg p-3">
                  <p className="m-0 text-[15px] font-semibold text-ink">{w(words, "sa.req.title", { brand: BRAND_NAME })}</p>
                  <p className="m-0 mt-1 text-[15px] text-ink" data-part="reason">{w(words, "sa.req.reason", { reason: r.reason })}</p>
                  <p className="m-0 mt-1 text-sm text-muted">{w(words, "sa.req.when", { asked: time(r.requestedAt), ends: time(r.expiresAt) })}</p>
                  <div className="mt-2 flex flex-wrap gap-3">
                    <button type="button" data-part="allow-request" className={btnQuiet} disabled={busy} onClick={() => void answer(r, true)}>{w(words, "sa.req.allow")}</button>
                    <button type="button" data-part="decline-request" className={btnQuiet} disabled={busy} onClick={() => void answer(r, false)}>{w(words, "sa.req.decline")}</button>
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
          {note ? <p role="status" className="m-0 text-sm text-muted">{note}</p> : null}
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
