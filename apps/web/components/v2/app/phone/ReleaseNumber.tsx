"use client";

import * as React from "react";

import type { ReleaseResult } from "@/lib/phone-picker/source";

import { btnQuiet, fieldInput, fieldLabel } from "../ui";

type Words = Record<string, string | undefined>;
const w = (words: Words, k: string) => words[k] ?? k;

/**
 * "Release this number" (owner, 15 Dec 2026; C1's Release D) under "More" on the number's card, for the Owner: closed it is one line and a quiet button; open it says what happens
 * (stops answering now, this month's rent is not refunded, another number later), asks to TYPE the number, and "Release now" stays off until the digits match. The server checks again.
 */
export function ReleaseNumber({ words, display, release }: { words: Words; display: string; release: (typed: string) => Promise<ReleaseResult> }) {
  const [open, setOpen] = React.useState(false);
  const [typed, setTyped] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [said, setSaid] = React.useState<{ ok: boolean; text: string } | null>(null);
  const digits = (v: string) => v.replace(/\D/g, "").replace(/^91(?=\d{10}$)/, "");
  const matches = digits(typed) !== "" && digits(typed) === digits(display);

  if (said?.ok) return <p role="status" data-part="released" className="mt-4 border-t border-line pt-4 text-[15px] text-ink">{said.text}</p>;
  const go = async () => {
    setBusy(true);
    const r = await release(typed);
    setBusy(false);
    if (r.ok) return setSaid({ ok: true, text: w(words, r.state === "release_pending" ? "rel.pending" : "rel.done") });
    setSaid({ ok: false, text: w(words, r.error === "invalid" ? "rel.err.match" : r.error === "step_up" ? "pick.err.stepup" : r.error === "forbidden" ? "pick.err.forbidden" : "rel.err.down") });
  };
  return (
    <section data-part="release" aria-labelledby="rel-title" className="mt-4 border-t border-line pt-4">
      <h4 id="rel-title" className="m-0 text-[15px] font-semibold text-ink">{w(words, "rel.title")}</h4>
      <p className="mt-1 mb-0 text-[15px] text-muted">{w(words, "rel.line")}</p>
      {!open ? (
        <button type="button" className={`${btnQuiet} mt-3`} onClick={() => setOpen(true)}>
          {w(words, "rel.title")}
        </button>
      ) : (
        <div className="mt-3 flex max-w-md flex-col gap-3">
          <p className="m-0 border-l-2 border-red-text pl-3 text-[15px] text-red-text">{w(words, "rel.warn")}</p>
          <div>
            <label htmlFor="rel-typed" className={fieldLabel}>
              {w(words, "rel.type")} <span className="font-normal tabular-nums text-muted">({display})</span>
            </label>
            <input id="rel-typed" inputMode="tel" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value.slice(0, 20))} className={fieldInput} />
          </div>
          {said && !said.ok ? <p role="alert" className="m-0 text-sm font-medium text-red-text">{said.text}</p> : null}
          <div className="flex flex-wrap gap-3">
            <button type="button" data-part="release-now" disabled={!matches || busy} onClick={() => void go()} className="min-h-11 rounded-md border border-red-text bg-red-bg px-4 font-semibold text-red-text disabled:opacity-60">
              {w(words, "rel.go")}
            </button>
            <button type="button" className={btnQuiet} onClick={() => (setOpen(false), setTyped(""), setSaid(null))}>
              {w(words, "rel.keep")}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
