"use client";

import type { Job } from "@/lib/jobs/types";

/** Turning these on makes real calls, answers customers or lets messages go out (Offers goes on with EVERY paused offer), so it is asked once first (owner's review, 23 Dec 2026). The words: `jobs.line.ask.<kind>`. */
export const ASKS: readonly Job["kind"][] = ["speed_to_lead", "answer_calls", "offers"];

const act = "inline-flex min-h-11 shrink-0 items-center rounded-lg border bg-surface px-4 text-[15px] font-semibold text-ink";

/** The ONE short question before something is turned on, in the row itself (no window): a sentence, "Turn on" and "Cancel". */
export function AskOn({ name, question, yes, no, onYes, onNo }: { name: string; question: string; yes: string; no: string; onYes: () => void; onNo: () => void }) {
  return (
    <div role="group" aria-label={name} data-part="job-ask" className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
      <p role="status" className="m-0 w-full text-[15px] text-ink">
        {question}
      </p>
      <button type="button" autoFocus onClick={onYes} className={`write-ctl ${act} border-ink`}>
        {yes}
      </button>
      <button type="button" onClick={onNo} className={`${act} border-edge`}>
        {no}
      </button>
    </div>
  );
}
