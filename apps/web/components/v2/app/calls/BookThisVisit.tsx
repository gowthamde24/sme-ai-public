"use client";

import * as React from "react";

import type { VisitAsked } from "@/lib/calls/visit-asked";

import type { SlotsResult } from "../visits/actions-types";
import type { AskConfirmation } from "../visits/ConfirmationBox";
import { say, type TodayWords } from "../today/today-words";
import type { BookFromCall } from "./book-from-call-types";
import { BookFromCallForm } from "./LazyBookFromCall";

export type BookThisVisitProps = {
  words: TodayWords;
  lang: string;
  base: string;
  callId: string;
  /** the call's `visit_asked`; undefined (an older API) or null (no visit asked): nothing is drawn */
  asked: VisitAsked | null | undefined;
  name: string | null;
  /** the bound actions; null = the person's role may not book (Owner, Admin, Sales may): no button */
  book: BookFromCall | null;
  slots: ((date: string) => Promise<SlotsResult>) | null;
  /** will this caller get the WhatsApp confirmation? absent = nothing is said about it */
  confirmation?: AskConfirmation;
  /** the moment the page was drawn; absent = when the form opens */
  now?: number;
  onBooked?: (message: string) => void;
  /** start with the form open (Today's one-line row opens the card and the form at once) */
  startOpen?: boolean;
  /** the place already says "Visit booked" (the call panel's outcome card): no second line for already_booked */
  quietBooked?: boolean;
  className?: string;
};

const button = "inline-flex min-h-11 items-center justify-center rounded-xl border border-brand-edge bg-brand px-4 text-sm font-bold text-on-brand hover:brightness-95";

/**
 * "Book this visit" on a call that asked for one (C1, 22 Dec 2026). Not bookable: the reason in one plain line (a test call, no number kept, on the do-not-contact list, already booked, cancelled), or nothing for a reason without
 * words (a live call). Bookable and the person may book: the button; pressing it loads the form (a chunk of its own). An older API sends no `visit_asked`: nothing is drawn.
 */
export function BookThisVisit(p: BookThisVisitProps) {
  const [open, setOpen] = React.useState(p.startOpen === true);
  // Cancel closes the form: the focus goes back to the button that opened it (not lost to the page)
  const back = React.useRef(false);
  const btn = React.useRef<HTMLButtonElement>(null);
  React.useEffect(() => {
    if (!open && back.current) btn.current?.focus();
    back.current = false;
  }, [open]);
  const a = p.asked;
  if (!a) return null;
  if (!a.bookable) {
    return a.reason && !(p.quietBooked && a.reason === "already_booked") ? (
      <p className={`m-0 text-sm text-muted ${p.className ?? ""}`} data-part="book-visit-why" data-reason={a.reason}>
        {say(p.words, `calls6.bv.r.${a.reason}`)}
      </p>
    ) : null;
  }
  if (!p.book || !p.slots) return null;
  if (!open) {
    return (
      <div className={p.className}>
        <button ref={btn} type="button" data-part="book-visit" onClick={() => setOpen(true)} className={button}>
          {say(p.words, "calls6.bv.book")}
        </button>
      </div>
    );
  }
  return (
    <div className={p.className}>
      <BookFromCallForm words={p.words} lang={p.lang} base={p.base} callId={p.callId} asked={a} name={p.name} book={p.book} slots={p.slots} confirmation={p.confirmation} now={p.now} onCancel={() => { back.current = true; setOpen(false); }} onBooked={p.onBooked} />
    </div>
  );
}
