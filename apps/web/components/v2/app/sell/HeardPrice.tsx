"use client";

import { useEffect, useRef } from "react";

import type { Say } from "../words";

const ASKED = '[data-part="heard-price"]';
/** After Yes: the next question, else the first field that is still open, else the heading; never Save, so that a second Enter does not save. (after React has drawn the answer) */
export function focusNext(): void {
  setTimeout(() => {
    const at = (what: string) => document.querySelector<HTMLElement>(what);
    (at(ASKED) ?? at('[role="dialog"] :is([aria-invalid="true"], [data-invalid], [data-open])') ?? at("#sell-title"))?.focus();
  }, 0);
}

/**
 * A price that was heard is a question until the owner answers it: "₹450. Is that the price?" with Yes and Change.
 * `amount` null = one question for the whole list above it, whose prices were read from a photo or a PDF ("Are these prices right?"); a wrong one is changed in its row.
 * When it appears, the first question gets the focus, so a screen reader says it; never while the owner is typing in a field.
 */
export function HeardPrice({ amount, busy, t, onYes, onChange }: { amount: string | null; busy: boolean; t: Say; onYes: () => void; onChange?: () => void }) {
  const question = amount === null ? t("jobs.sell.say.sure_all") : t("jobs.sell.say.sure", { price: amount });
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (document.querySelector(ASKED) === box.current && !document.activeElement?.matches("input, textarea, select")) box.current?.focus();
  }, []);
  return (
    <div ref={box} tabIndex={-1} role="group" aria-label={question} data-part="heard-price" className="flex flex-col gap-2.5 rounded-xl bg-[var(--jb-info-soft)] px-3.5 py-3">
      <p className="m-0 text-[20px] font-bold leading-snug text-ink">{question}</p>
      <div className="flex flex-wrap gap-2.5">
        <button type="button" data-action="price-yes" disabled={busy} onClick={onYes} className="jb-press inline-flex min-h-12 min-w-24 items-center justify-center rounded-md border border-brand-edge bg-brand px-5 text-[16px] font-bold text-on-brand">
          {t(amount === null ? "jobs.sell.say.yes_all" : "jobs.sell.say.yes")}
        </button>
        {onChange ? (
          <button type="button" data-action="price-change" disabled={busy} onClick={onChange} className="jb-press inline-flex min-h-12 min-w-24 items-center justify-center rounded-md border border-edge bg-surface px-5 text-[16px] font-semibold text-ink">
            {t("jobs.sell.u.change")}
          </button>
        ) : null}
      </div>
    </div>
  );
}
