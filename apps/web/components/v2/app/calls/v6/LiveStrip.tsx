"use client";

import { IntentLink as Link } from "../../NavGroups"; // (no automatic prefetch: this screen refreshes itself while a call is live, and every refresh would ask for every Link in sight again)
import * as React from "react";

import { Orb } from "@/components/v2/Orb";
import { clockShort } from "@/lib/calls/format";

import { makeT, type Words } from "../../words";

export type LiveCall = { id: string; who: string; direction: "inbound" | "outbound"; elapsedS: number; answered: boolean; href: string };

/**
 * The live strip at the top of the Calls page (approved mock): one white row, the real circle, "N live now", under it each caller as "Meena · outbound · 1:24" with a timer that counts on, then "Open Meena" (the first live call; the other names are links).
 * Drawn only when calls are live. The timers count on from the API's own seconds (since the call was ANSWERED), once a second while the tab is in view. The page reads itself again every few seconds and brings fresh
 * seconds each time: the strip's own count starts again from 0 with each new reading, or the time on screen is counted twice (the real call of 22 Dec: strip 1:06 while the list and the panel said 0:40).
 * There is no Listen button: the API cannot stream a call to the app, and a control that does nothing is not shown (owner, 2 Dec 2026).
 */
export function LiveStrip({ words, calls }: { words: Words; calls: readonly LiveCall[] }) {
  const t = makeT(words);
  const reading = calls.map((c) => `${c.id}:${c.elapsedS}`).join(",");
  const [since, setSince] = React.useState({ reading, s: 0 });
  React.useEffect(() => {
    const start = Date.now();
    const id = setInterval(() => {
      if (document.visibilityState === "visible") setSince({ reading, s: Math.floor((Date.now() - start) / 1000) });
    }, 1000);
    return () => clearInterval(id);
  }, [reading]);
  const extra = since.reading === reading ? since.s : 0; // a count from an older reading is never added to new seconds
  if (calls.length === 0) return null;
  const first = calls[0];
  return (
    <section aria-label={t("calls6.live.title", { n: calls.length })} data-part="live-strip" className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface p-3 shadow-[var(--v2-shadow)]">
      <Orb px={44} state="listen" />
      <div className="min-w-0 flex-1">
        <p className="m-0 text-[15px] font-bold" role="status">
          {t("calls6.live.title", { n: calls.length })}
        </p>
        <ul className="m-0 flex list-none flex-wrap gap-x-3 gap-y-0.5 p-0 text-[13px] text-muted">
          {calls.map((c) => (
            <li key={c.id} data-live-call={c.id}>
              <Link href={c.href} scroll={false} className="hover:underline">
                {c.who}
              </Link>
              {" · "}
              {t(c.direction === "outbound" ? "calls6.dir.outbound" : "calls6.dir.incoming")}
              {" · "}
              <span className="tabular-nums">{c.answered ? clockShort(c.elapsedS + extra) : t("ph.state.ringing")}</span>
            </li>
          ))}
        </ul>
      </div>
      <Link href={first.href} scroll={false} className="inline-flex min-h-11 items-center rounded-xl bg-brand px-3.5 text-[13px] font-bold text-on-brand">
        {t("calls6.live.open_name", { name: first.who })}
      </Link>
    </section>
  );
}
