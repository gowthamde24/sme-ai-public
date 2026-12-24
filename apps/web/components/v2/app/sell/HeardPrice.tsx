"use client";

import { useEffect, useRef } from "react";

import type { Say } from "../words";

const ASKED = '[data-part="heard-price"]:not([data-all])';
/** One question for a whole list: the owner starts at the top of the list, never at "Yes, all" below prices that were not on the screen yet. */
const listTop = (): void => {
  const top = document.getElementById("sell-title");
  const scroll = top?.closest('[role="dialog"]')?.querySelector<HTMLElement>('[data-part="sell-scroll"]');
  if (scroll) scroll.scrollTop = 0;
  top?.focus();
};
/** After Yes: the next question, else the first field that is still open, else the heading; never Save, so that a second Enter does not save. (after React has drawn the answer) */
export function focusNext(): void {
  setTimeout(() => {
    const at = (what: string) => document.querySelector<HTMLElement>(what);
    if (!at(ASKED) && at('[data-part="heard-price"][data-all]')) return listTop();
    (at(ASKED) ?? at('[role="dialog"] :is([aria-invalid="true"], [data-invalid], [data-open])') ?? at("#sell-title"))?.focus();
  }, 0);
}

/** The words that went from the name into the price ("Saree 1500"), once the price is another one: one press puts them back. */
export function PutBack({ words, busy, t, onPut }: { words: string | null; busy: boolean; t: Say; onPut: () => void }) {
  if (!words) return null;
  return (
    <button type="button" data-action="put-back" disabled={busy} onClick={onPut} className="jb-press inline-flex min-h-11 items-center self-start rounded-md border border-edge bg-surface px-3.5 text-[14px] font-semibold text-ink">
      {t("jobs.sell.say.put_back", { words })}
    </button>
  );
}

/**
 * A price that was heard is a question until the owner answers it: "₹450. Is that the price?" with Yes and Change.
 * `amount` null = one question for the whole list above it, whose prices were said, or read from a photo or a PDF ("Are these prices right?"); a wrong one is changed in its row.
 * `prices` = several prices of one row ("Retail ₹1,500 · Wholesale ₹1,200"): all of them are named in the question.
 * When it appears, the first question gets the focus, so a screen reader says it (the question for a whole list: the heading above the list, and the list from its top); never while the owner is typing in a field.
 */
export function HeardPrice({ amount, count = 0, prices, busy, t, onYes, onChange }: { amount: string | null; /** how many prices the question for the whole list is about (always more than one) */ count?: number; prices?: string; busy: boolean; t: Say; onYes: () => void; onChange?: () => void }) {
  const question = prices ? t("jobs.sell.say.sure_these", { prices }) : amount === null ? t("jobs.sell.say.sure_all", { n: count }) : t("jobs.sell.say.sure", { price: amount });
  const all = amount === null && !prices;
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (all) {
      if (!document.querySelector(ASKED) && !document.activeElement?.matches("input, textarea, select")) listTop();
    } else if (document.querySelector(ASKED) === box.current && !document.activeElement?.matches("input, textarea, select")) box.current?.focus();
  }, [all]);
  return (
    <div ref={box} tabIndex={-1} role="group" aria-label={question} data-part="heard-price" data-all={all ? "" : undefined} className="flex flex-col gap-2.5 rounded-xl bg-[var(--jb-info-soft)] px-3.5 py-3">
      <p className="m-0 text-[20px] font-bold leading-snug text-ink">{question}</p>
      <div className="flex flex-wrap gap-2.5">
        <button type="button" data-action="price-yes" disabled={busy} onClick={onYes} className="jb-press inline-flex min-h-12 min-w-24 items-center justify-center rounded-md border border-brand-edge bg-brand px-5 text-[16px] font-bold text-on-brand">
          {t(all ? "jobs.sell.say.yes_all" : "jobs.sell.say.yes")}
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
