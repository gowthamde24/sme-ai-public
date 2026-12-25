"use client";

import { useId } from "react";

import type { Job, PlanGate } from "@/lib/jobs/types";

/** Turning these on makes real calls, answers customers or lets messages go out (Offers goes on with EVERY paused offer), so it is asked once first (owner's review, 23 Dec 2026). The words: `jobs.line.ask.<kind>`. */
export const ASKS: readonly Job["kind"][] = ["speed_to_lead", "answer_calls", "offers"];

/** Turning this one off is asked once too: it is the same as the main assistant's switch, the calls to the number stop being answered (owner, 25 Dec 2026). The words: `jobs.line.off.*`. */
export const asksOff = (kind: Job["kind"]): boolean => kind === "answer_calls";

/** Where what is missing is fixed; the words of the link: `jobs.line.act.<gate>`. */
export const gateHref = (base: string, gate: PlanGate): string => `${base}/${gate === "no_name" ? "settings?section=business" : gate === "no_number" ? "phone-number" : gate === "no_whatsapp" ? "integrations" : "billing"}`;

const act = "inline-flex min-h-11 shrink-0 items-center rounded-lg border bg-surface px-4 text-[15px] font-semibold text-ink";

/** The ONE short question before something is turned on, in the row itself (no window): a sentence, "Turn on" and "Cancel". */
export function AskOn({ name, question, yes, no, onYes, onNo }: { name: string; question: string; yes: string; no: string; onYes: () => void; onNo: () => void }) {
  const q = useId();
  return (
    <div role="group" aria-label={name} data-part="job-ask" className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
      <p id={q} role="status" className="m-0 w-full text-[15px] text-ink">
        {question}
      </p>
      <button type="button" autoFocus aria-describedby={q} onClick={onYes} className={`write-ctl ${act} border-ink`}>
        {yes}
      </button>
      <button type="button" onClick={onNo} className={`${act} border-edge`}>
        {no}
      </button>
    </div>
  );
}

/** The answer to a switch never came (a dropped connection): nobody knows whether it worked, so nothing is claimed. "Look again" reads only this again, so what somebody was typing on the page stays (without `onLook`: the page loads again). */
export function LostNote({ text, look, busy = false, onLook }: { text: string; look: string; busy?: boolean; onLook?: () => void }) {
  return (
    <div role="alert" data-part="switch-lost" className="mt-3 flex flex-wrap items-center gap-2 text-[15px] text-red-text">
      <span className="min-w-0">{text}</span>
      <button type="button" disabled={busy} onClick={onLook ?? (() => window.location.reload())} className={`${act} border-edge disabled:opacity-60`}>
        {look}
      </button>
    </div>
  );
}
