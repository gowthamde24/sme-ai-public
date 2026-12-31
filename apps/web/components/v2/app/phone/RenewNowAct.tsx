"use client";

import * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";
import type { RenewNowResult } from "@/lib/phone-picker/renewal";

import { makeT, type Words } from "../words";

const DAY: Intl.DateTimeFormatOptions = { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" };
const dayIn = (v: string | null | undefined, locale: string): string => (v ? new Date(`${v}T12:00:00+05:30`).toLocaleDateString(locale, DAY) : "");

/**
 * "Renew now" on a number that is due soon, in grace or held (31 Dec 2026; C1's docs/contracts/number-renewal.md). It takes money, so it never takes it in one press: the button names the price, a step asks once ("Take \u20b9499 from your credits now and renew this number for another month?"),
 * and after it a line says the new last day. The Owner presses it, the API asks for the second factor and takes the month from the credits (the whole price or nothing). Short of credits it says so and nothing changes.
 */
export function RenewNowAct({ words, id, renew, price = "", locale = "en-IN", stopped = false }: { words: Words; id: string; renew: (id: string) => Promise<RenewNowResult>; /** the monthly price in rupees, from the number's own answer: without one there is no button (nothing is asked for an amount nobody can name) */ price?: string; /** renewal was stopped: Renew now switches it on again, and the question says so */ stopped?: boolean; locale?: string }) {
  const t = makeT(words);
  const [asking, setAsking] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [done, setDone] = React.useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    setError(null);
    const r = await renew(id).catch(() => ({ ok: false as const, error: "down" as const }));
    setBusy(false);
    setAsking(false);
    if (r.ok) return setDone(dayIn(r.number.paidUntil ?? r.number.renewsOn, locale));
    setError(r.error === "step_up" ? "ren.err.stepup" : r.error === "credits" ? "ren.err.credits" : r.error === "released" ? "ren.err.released" : r.error === "no_rent" ? "ren.err.norent" : r.error === "forbidden" ? "ren.err.forbidden" : "ren.err.down");
  };
  if (!price) return null;
  return (
    <div data-part="renew-now-act" className="mt-3">
      {done !== null ? (
        <p role="status" data-part="renewed" className="m-0 text-[15px] font-semibold text-ink">{t("ren.now.done", { date: done })}</p>
      ) : asking ? (
        <div className="flex max-w-md flex-col gap-3">
          <p className="m-0 border-l-2 border-amber-text pl-3 text-[15px] text-ink">{t(stopped ? "ren.now.confirm.stopped" : "ren.now.confirm", { price })}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" data-part="renew-now-yes" disabled={busy} onClick={() => void go()} className={quietButton}>{t("ren.now.yes")}</button>
            <button type="button" disabled={busy} onClick={() => setAsking(false)} className={quietButton}>{t("ren.now.no")}</button>
          </div>
        </div>
      ) : (
        <button type="button" data-part="renew-now" onClick={() => setAsking(true)} className={quietButton}>{t("ren.now.price", { price })}</button>
      )}
      {error ? (
        <p role="alert" className="m-0 mt-2 text-sm font-medium text-red-text">{t(error)}</p>
      ) : null}
    </div>
  );
}
