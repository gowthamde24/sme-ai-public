"use client";

import * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";
import type { RenewalResult } from "@/lib/phone-picker/renewal";

import { makeT, type Words } from "../words";

/**
 * "Stop renewing" (a confirm step says it keeps answering until the last paid day, then it is released, and nothing more is taken) or, for a number that is ending, "Keep this number" (owner, 15 Dec 2026; C1's Release D).
 * The Owner acts; the API asks for the second factor. The page is read again by the action, so the card's own line then says "Ends on" or "Renews on".
 */
export function RenewalAct({ words, id, ending, until, renew, releases = false }: { words: Words; id: string; ending: boolean; /** C1's release part works: only then the step says "then it is released" */ releases?: boolean; /** the last paid day, in words */ until: string; renew: (id: string, on: boolean) => Promise<RenewalResult> }) {
  const t = makeT(words);
  const [asking, setAsking] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const go = async (on: boolean) => {
    setBusy(true);
    setError(null);
    const r = await renew(id, on).catch(() => ({ ok: false as const, error: "down" as const }));
    setBusy(false);
    setAsking(false);
    if (!r.ok) setError(r.error === "step_up" ? "ren.err.stepup" : r.error === "held" ? "ren.err.held" : r.error === "released" ? "ren.err.released" : r.error === "no_rent" ? "ren.err.norent" : r.error === "forbidden" ? "ren.err.forbidden" : "ren.err.down");
  };
  return (
    <div data-part="renewal-act" className="mt-4">
      {ending ? (
        <button type="button" data-part="keep-number" disabled={busy} onClick={() => void go(true)} className={quietButton}>
          {t("ren.keep")}
        </button>
      ) : asking ? (
        <div className="flex max-w-md flex-col gap-3">
          <p className="m-0 border-l-2 border-amber-text pl-3 text-[15px] text-ink">{t(releases ? "ren.stop.warn" : "ren.stop.warn.soft", { date: until })}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" data-part="stop-now" disabled={busy} onClick={() => void go(false)} className={quietButton}>
              {t("ren.stop")}
            </button>
            <button type="button" disabled={busy} onClick={() => setAsking(false)} className={quietButton}>
              {t("ren.keep.renewing")}
            </button>
          </div>
        </div>
      ) : (
        <button type="button" data-part="stop-renewing" onClick={() => setAsking(true)} className={quietButton}>
          {t("ren.stop")}
        </button>
      )}
      {error ? (
        <p role="alert" className="m-0 mt-2 text-sm font-medium text-red-text">
          {t(error)}
        </p>
      ) : null}
    </div>
  );
}
