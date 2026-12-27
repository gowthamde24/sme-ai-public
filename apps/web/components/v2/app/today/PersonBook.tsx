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
  /** the card was opened from the row's button: the form starts open */
  startOpen?: boolean;
};

/**
 * "Book this visit" on Today's card of a caller who asked for a visit (C1, 22 Dec 2026), as a chunk of its own (LazyPersonBook): the card's button and form, and the one plain line saying why it cannot be booked.
 * Today's first load carries only PersonCard's `can` (which decides the Visits link); everything here arrives after. Until it does, or if it never does, the card still says the caller wants to visit (its title, server-known).
 */
export function PersonBook({ c, ctx, can, startOpen }: PersonBookProps) {
  const store = useNeeds();
  const b = c.book;
  if (!b) return null;
  // the same person's other calls for the same visit (visit-group.ts) are settled by this one booking; if that fails they stay, with the reason
  const booked = (message: string) => {
    store.notify(message);
    const [id, ...rest] = c.also ?? [];
    const done = ctx.actions?.callHandled;
    if (!id || !done) return;
    const failed = (why: string) => store.notify(`${message} ${why}`);
    done(id, rest).then(
      (r) => (r.ok ? store.update(c.key, (x) => (x.type === "person" ? { ...x, also: undefined } : x)) : failed(r.error)),
      () => failed(say(ctx.words, "today.err.generic")),
    );
  };
  const book = can ? (ctx.actions?.bookFromCall ?? null) : null;
  const slots = can ? (ctx.actions?.visit?.slots ?? null) : null;
  return <BookThisVisit words={ctx.words} lang={ctx.lang} base={b.base} callId={c.id} asked={b.asked} name={b.name} book={book} slots={slots} confirmation={ctx.actions?.callConfirmation} now={ctx.now} startOpen={startOpen} onBooked={booked} />;
}
