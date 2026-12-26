"use client";

import * as React from "react";

import type { ReturnCall, ReturnCallError } from "@/lib/return-call/types";

import { alertBox, btnMain, btnQuiet, fieldHelp, okBox, surface } from "../ui";
import { makeT, type Words } from "../words";

type Out = { ok: true; data: ReturnCall } | { ok: false; error: ReturnCallError };

/** Settings > AI assistant > "Call back people who hung up": ONE switch, only the Owner's, off until they turn it on. One plain sentence says what it does, one what it never does. The state shown is what the API answered; nothing here says that a call was made. */
export function ReturnCallSwitch({ words, initial, change }: { words?: Words; initial: ReturnCall; change: (enabled: boolean) => Promise<Out> }) {
  const t = makeT(words);
  const [on, setOn] = React.useState(initial.enabled);
  const [error, setError] = React.useState<ReturnCallError | null>(null);
  const [done, setDone] = React.useState(false);
  const [busy, startChange] = React.useTransition();
  const flip = () =>
    startChange(async () => {
      setError(null);
      setDone(false);
      const r = await change(!on);
      if (r.ok) {
        setOn(r.data.enabled);
        setDone(true);
      } else setError(r.error);
    });
  return (
    <section className={`${surface} flex flex-col gap-3`} aria-labelledby="rcs-h" data-part="return-call">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 id="rcs-h" className="text-lg font-semibold text-ink">{t("rcs.title")}</h2>
        <span data-state={on ? "on" : "off"} className={`rounded-md px-3 py-1 text-xs font-semibold ${on ? "bg-green-bg text-green-text" : "bg-surface-2 text-muted"}`}>{t(on ? "rcs.on" : "rcs.off")}</span>
      </div>
      <p className="text-sm text-muted">{t("rcs.what")}</p>
      <p className={fieldHelp}>{t("rcs.never")}</p>
      <div>
        <button type="button" className={on ? btnQuiet : btnMain} disabled={busy} onClick={flip}>
          {t(on ? "rcs.turnoff" : "rcs.turnon")}
        </button>
      </div>
      {error ? <p role="alert" className={alertBox}>{t(`rcs.err.${error}` as "rcs.err.down")}</p> : null}
      {done ? <p role="status" className={okBox}>{t(on ? "rcs.done.on" : "rcs.done.off")}</p> : null}
    </section>
  );
}
