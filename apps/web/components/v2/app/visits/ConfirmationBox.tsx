"use client";

import * as React from "react";

import type { ConfirmationReason, VisitConfirmation } from "@/lib/api/visit-confirmation";

import { say, type TodayWords } from "../today/today-words";

/** What the server answers: off = the feature is not there (nothing is drawn, nothing is sent along); error = it could not be read. */
export type ConfirmationResult = { state: "off" } | { state: "error" } | ({ state: "known" } & VisitConfirmation);
export type AskConfirmation = (id: string) => Promise<ConfirmationResult>;

/**
 * "Send the customer a confirmation on WhatsApp" beside a booking (25 Dec 2026): the person sees BEFORE saving whether a message goes out, and can untick it. `send` is what the booking carries: true or false only when the box was
 * on the screen, else undefined. `checking` = not known yet: the booking waits for it. `id` null = no customer chosen yet.
 */
export function useConfirmation(ask: AskConfirmation | null | undefined, id: string | null) {
  const [got, setGot] = React.useState<{ id: string; r: ConfirmationResult } | null>(null);
  const [choice, setChoice] = React.useState<{ id: string; on: boolean } | null>(null);
  React.useEffect(() => {
    if (!ask || id === null) return;
    let live = true;
    const done = (r: ConfirmationResult) => live && setGot({ id, r });
    ask(id).then(done, () => done({ state: "error" }));
    return () => {
      live = false;
    };
    // the action is bound once per page: asking again on every draw would ask for ever
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  const result = ask && id !== null && got?.id === id ? got.r : null;
  const checking = !!ask && id !== null && result === null;
  const boxed = result?.state === "known" && result.willSend;
  const on = boxed ? (choice?.id === id ? choice.on : result.ticked) : false;
  return { result, checking, on, setOn: (v: boolean) => id !== null && setChoice({ id, on: v }), send: boxed ? on : undefined };
}

export function ConfirmationBox({ words, c, blocked = null }: { words: TodayWords; c: ReturnType<typeof useConfirmation>; blocked?: ConfirmationReason | null }) {
  const r = c.result;
  if (c.checking) return <p role="status" className="m-0 text-sm text-muted">{say(words, "visits.wa.checking")}</p>;
  if (!r || r.state === "off") return null;
  if (r.state === "error") return <p className="m-0 text-sm text-muted" data-part="wa-confirm-unknown">{say(words, "visits.wa.unknown")}</p>;
  const why = r.willSend ? blocked : r.reason;
  if (!r.willSend || blocked) {
    return (
      <p className="m-0 text-sm text-muted" data-part="wa-confirm-none" data-reason={why ?? undefined}>
        {say(words, "visits.wa.none")}{why ? ` ${say(words, `visits.wa.r.${why}`)}` : ""}
      </p>
    );
  }
  return (
    <div data-part="wa-confirm">
      <label className="flex min-h-11 items-center gap-3 text-base">
        <input type="checkbox" checked={c.on} onChange={(e) => c.setOn(e.target.checked)} className="size-6 shrink-0 accent-brand-text" />
        {say(words, "visits.wa.box")}
      </label>
      {c.on && r.when === "morning" ? <p className="m-0 text-sm text-muted">{say(words, "visits.wa.morning")}</p> : null}
    </div>
  );
}
