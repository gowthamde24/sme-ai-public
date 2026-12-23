"use client";

import { useEffect, useRef } from "react";

import type { Say } from "../words";

const ASKED = '[data-part="heard-price"]';
/** After Yes: the next question if there is one, else the button that saves. (after React has drawn the answer) */
export function focusNext(): void {
  setTimeout(() => {
    const next = document.querySelector<HTMLElement>(ASKED) ?? document.querySelector<HTMLElement>('[role="dialog"] :is([data-action="import-add"], [data-action="save-all"], button[type="submit"]):not(:disabled)');
    next?.focus();
  }, 0);
}

/**
 * A price that was heard is a question until the owner answers it: "₹450. Is that the price?" with Yes and Change.
 * When it appears, the first question gets the focus, so a screen reader says it; never while the owner is typing in a field.
 */
export function HeardPrice({ amount, busy, t, onYes, onChange }: { amount: string; busy: boolean; t: Say; onYes: () => void; onChange: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (document.querySelector(ASKED) === box.current && !document.activeElement?.matches("input, textarea, select")) box.current?.focus();
  }, []);
  return (
    <div ref={box} tabIndex={-1} role="group" aria-label={t("jobs.sell.say.sure", { price: amount })} data-part="heard-price" className="flex flex-col gap-2.5 rounded-xl bg-[var(--jb-info-soft)] px-3.5 py-3">
      <p className="m-0 text-[20px] font-bold leading-snug text-ink">{t("jobs.sell.say.sure", { price: amount })}</p>
      <div className="flex flex-wrap gap-2.5">
        <button type="button" data-action="price-yes" disabled={busy} onClick={onYes} className="jb-press inline-flex min-h-12 min-w-24 items-center justify-center rounded-md border border-brand-edge bg-brand px-5 text-[16px] font-bold text-on-brand">
          {t("jobs.sell.say.yes")}
        </button>
        <button type="button" data-action="price-change" disabled={busy} onClick={onChange} className="jb-press inline-flex min-h-12 min-w-24 items-center justify-center rounded-md border border-edge bg-surface px-5 text-[16px] font-semibold text-ink">
          {t("jobs.sell.u.change")}
        </button>
      </div>
    </div>
  );
}
