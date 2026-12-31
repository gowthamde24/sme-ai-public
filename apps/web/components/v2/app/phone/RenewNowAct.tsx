"use client";

import * as React from "react";

import { quietButton } from "@/components/v2/quiet-button";
import type { RenewNowResult } from "@/lib/phone-picker/renewal";

import { makeT, type Words } from "../words";

/**
 * "Renew now" on a number that is due soon, in grace or held (31 Dec 2026; C1's docs/contracts/number-renewal.md): the Owner presses it, the API asks for the second factor and takes the month now from the credits (the whole price or nothing). A number that is
 * short of credits says so in words ("add credits first"); nothing changes then. The page is read again by the action, so the card's own lines show the new paid-until day.
 */
export function RenewNowAct({ words, id, renew }: { words: Words; id: string; renew: (id: string) => Promise<RenewNowResult> }) {
  const t = makeT(words);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    setError(null);
    const r = await renew(id).catch(() => ({ ok: false as const, error: "down" as const }));
    setBusy(false);
    if (!r.ok) setError(r.error === "step_up" ? "pick.err.stepup" : r.error === "credits" ? "ren.err.credits" : r.error === "held" ? "ren.err.held" : r.error === "released" ? "ren.err.released" : r.error === "forbidden" ? "pick.err.forbidden" : "ren.err.down");
  };
  return (
    <div data-part="renew-now-act" className="mt-3">
      <button type="button" data-part="renew-now" disabled={busy} onClick={() => void go()} className={quietButton}>
        {t("ren.now")}
      </button>
      {error ? (
        <p role="alert" className="m-0 mt-2 text-sm font-medium text-red-text">
          {t(error)}
        </p>
      ) : null}
    </div>
  );
}
