"use client";

import * as React from "react";

import { BookThisVisit } from "../calls/BookThisVisit";
import { useNeeds } from "./needs-store";
import type { Ctx } from "./NeedsYou";
import { say } from "./today-words";
import type { NeedsCard } from "./types";

export type PersonBookProps = {
  c: Extract<NeedsCard, { type: "person" }>;
  ctx: Ctx;
  /** PersonCard's one decision (it also hides the Visits link before this chunk arrives): the API says the press can work, and this person may book on this screen */
  can: boolean;
  /** given = the one-line row: "Book this visit" as a button that opens the card with the form (the row draws it only when `can`) */
  onOpen?: () => void;
  /** the row's button class (Today's own) */
  className?: string;
  /** the card was opened from the row's button: the form starts open */
  startOpen?: boolean;
};

/**
 * "Book this visit" on Today's card of a caller who asked for a visit (C1, 22 Dec 2026), as a chunk of its own (LazyPersonBook): the row's button, the card's button and form, and the one plain line saying why it cannot be booked.
 * Today's first load carries only PersonCard's `can` (which decides the Visits link); everything here arrives after. Until it does, or if it never does, the card still says the caller wants to visit (its title, server-known).
 */
export function PersonBook({ c, ctx, can, onOpen, className, startOpen }: PersonBookProps) {
  const store = useNeeds();
  const b = c.book;
  if (!b) return null;
  if (onOpen) {
    // a real button: Tab reaches it, Enter and Space press it; its name is the words on it, in the person's language
    return (
      <button type="button" data-part="row-book-visit" onClick={onOpen} className={className}>
        {say(ctx.words, "calls6.bv.book")}
      </button>
    );
  }
  const book = can ? (ctx.actions?.bookFromCall ?? null) : null;
  const slots = can ? (ctx.actions?.visit?.slots ?? null) : null;
  return <BookThisVisit words={ctx.words} lang={ctx.lang} base={b.base} callId={c.id} asked={b.asked} name={b.name} book={book} slots={slots} confirmation={ctx.actions?.callConfirmation} now={ctx.now} startOpen={startOpen} onBooked={(m) => store.notify(m)} />;
}
