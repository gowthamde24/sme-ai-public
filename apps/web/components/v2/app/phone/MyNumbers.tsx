"use client";

import Link from "next/link";
import * as React from "react";

import type { PlannedNumber, RenewalResult } from "@/lib/phone-picker/renewal";

import { btnQuiet } from "../ui";

type Words = Record<string, string | undefined>;
const w = (words: Words, k: string, vars: Record<string, string> = {}) => Object.entries(vars).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), words[k] ?? k);
const date = (d: string | null, locale: string) => (d ? new Date(`${d}T12:00:00+05:30`).toLocaleDateString(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" }) : "");

/**
 * Your numbers and their renewal (owner, 15 Dec 2026; C1's Release D). A renewing number: "Renews on <date> · ₹499 from your credits" and "Stop renewing" (a confirm step says it keeps answering
 * until the last paid day, then it is released, and nothing more is taken). An ending one: "Ends on <date>" and "Keep this number" until then. "Get another number" while one is ending
 * (up to two at once). The Owner acts; the API asks for the second factor.
 */
export function MyNumbers({ words, numbers, canAdd, buyHref, owner, locale, renew }: { words: Words; numbers: PlannedNumber[]; canAdd: boolean; buyHref: string; owner: boolean; locale: string; renew: (id: string, on: boolean) => Promise<RenewalResult> }) {
  const [rows, setRows] = React.useState(numbers);
  const [asking, setAsking] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [said, setSaid] = React.useState<{ id: string; text: string } | null>(null);
  const go = async (n: PlannedNumber, on: boolean) => {
    setBusy(true);
    const r = await renew(n.id, on);
    setBusy(false);
    setAsking(null);
    if (r.ok) {
      setRows((all) => all.map((x) => (x.id === n.id ? r.number : x)));
      setSaid(null);
    } else setSaid({ id: n.id, text: w(words, r.error === "step_up" ? "pick.err.stepup" : r.error === "held" ? "ren.err.held" : r.error === "released" ? "ren.err.released" : r.error === "forbidden" ? "pick.err.forbidden" : "ren.err.down") });
  };
  const ending = rows.some((n) => n.lifecycle === "ending");
  return (
    <section data-part="my-numbers" aria-labelledby="mn-title" className="mt-6 border-t border-line pt-4">
      <h2 id="mn-title" className="m-0 text-base font-semibold text-ink">{w(words, "ren.title")}</h2>
      <ul className="m-0 mt-2 flex list-none flex-col p-0">
        {rows.map((n) => (
          <li key={n.id} data-number={n.number} data-lifecycle={n.lifecycle} className="border-b border-line py-3">
            <p className="m-0 text-[17px] font-semibold tabular-nums text-ink">
              {n.display} <small className="text-sm font-normal text-muted">{w(words, `pick.type.short.${n.type}`)}</small>
            </p>
            <p className="m-0 mt-1 text-[15px] text-muted" data-part="renewal-line">
              {n.lifecycle === "released"
                ? w(words, "ren.released")
                : n.lifecycle === "ending"
                  ? w(words, "ren.ends", { date: date(n.endsOn, locale) })
                  : n.lifecycle === "held"
                    ? w(words, "ren.held")
                    : w(words, "ren.renews", { date: date(n.renewsOn, locale), rent: n.rentText })}
            </p>
            {owner && asking === n.id ? (
              <div className="mt-2 flex max-w-md flex-col gap-2">
                <p className="m-0 border-l-2 border-amber-text pl-3 text-[15px] text-ink">{w(words, "ren.stop.warn", { date: date(n.renewsOn, locale) })}</p>
                <div className="flex flex-wrap gap-3">
                  <button type="button" data-part="stop-now" disabled={busy} onClick={() => void go(n, false)} className={btnQuiet}>{w(words, "ren.stop")}</button>
                  <button type="button" disabled={busy} onClick={() => setAsking(null)} className={btnQuiet}>{w(words, "ren.keep.renewing")}</button>
                </div>
              </div>
            ) : owner && n.lifecycle === "active" && n.renewal === "on" ? (
              <button type="button" data-part="stop-renewing" onClick={() => setAsking(n.id)} className={`${btnQuiet} mt-2`}>{w(words, "ren.stop")}</button>
            ) : owner && n.lifecycle === "ending" ? (
              <button type="button" data-part="keep-number" disabled={busy} onClick={() => void go(n, true)} className={`${btnQuiet} mt-2`}>{w(words, "ren.keep")}</button>
            ) : null}
            {said?.id === n.id ? <p role="alert" className="m-0 mt-2 text-sm font-medium text-red-text">{said.text}</p> : null}
          </li>
        ))}
      </ul>
      {owner && canAdd && ending ? (
        <p className="m-0 mt-3">
          <Link href={buyHref} data-part="get-another" className={btnQuiet}>{w(words, "ren.another")}</Link>
        </p>
      ) : null}
    </section>
  );
}
