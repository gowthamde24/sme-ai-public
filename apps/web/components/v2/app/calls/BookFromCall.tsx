"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { saidWords, type VisitAsked } from "@/lib/calls/visit-asked";

import { todayInIndia } from "../visits/dates";
import { ConfirmationBox, useConfirmation, type AskConfirmation } from "../visits/ConfirmationBox";
import { SlotPicker, type SlotChoice } from "../visits/SlotPicker";
import type { SlotsResult } from "../visits/actions-types";
import { indiaDay, indiaHhmm } from "../today/time";
import { say, type TodayWords } from "../today/today-words";
import type { BookFromCall, BookFromCallResult } from "./book-from-call-types";

export type BookFromCallFormProps = {
  words: TodayWords;
  lang: string;
  base: string;
  callId: string;
  asked: VisitAsked;
  /** the caller's name from the call (prefills the field); null = empty, with the hint "Name (optional)" */
  name: string | null;
  book: BookFromCall;
  slots: (date: string) => Promise<SlotsResult>;
  /** will this caller get the WhatsApp confirmation? absent = nothing is said about it */
  confirmation?: AskConfirmation;
  /** the moment the page was drawn (today's India date is the first day that can be picked); absent = when the form opens */
  now?: number;
  onCancel: () => void;
  /** a booking went through: Today tells it in its own notice line as well */
  onBooked?: (message: string) => void;
};

/** The day and the slot the form starts with: the clear time the caller agreed (the person still confirms), else today with no time picked (never a guess from the caller's words). */
export function startChoice(asked: VisitAsked, now: number): SlotChoice {
  if (asked.at) return { date: indiaDay(asked.at), slot: indiaHhmm(asked.at) };
  return { date: todayInIndia(now), slot: null };
}

const field = "min-h-12 w-full rounded-lg border border-edge bg-surface px-3 text-base text-ink focus:border-brand-edge";
const primary = "inline-flex min-h-11 items-center justify-center rounded-xl border border-brand-edge bg-brand px-4 text-sm font-bold text-on-brand hover:brightness-95 disabled:opacity-60";
const quiet = "inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-surface px-4 text-sm font-semibold text-ink hover:bg-surface-2 disabled:opacity-60";

/**
 * "Book this visit" (C1, 22 Dec 2026), the form that opens when the person presses the button on a call (the Calls panel or Today): the name (prefilled with the caller's name when the call has one), the day and a free time
 * (the caller's agreed time preselected, else picked from the day's free times), and "Book visit". ONE press books the visit and saves the caller as a customer; whether the caller gets a WhatsApp confirmation stands beside the button and can be unticked. Loaded as a chunk of its own
 * only when the button is pressed (LazyBookFromCall), so neither page's first load carries it.
 */
export function BookFromCallForm(p: BookFromCallFormProps) {
  const router = useRouter();
  const [now] = React.useState(() => p.now ?? Date.now());
  const [wished] = React.useState<SlotChoice>(() => startChoice(p.asked, now));
  const [choice, setChoice] = React.useState<SlotChoice>(wished);
  const [taken, setTaken] = React.useState(false); // the agreed time turned out to be full: the line "the time the caller agreed is picked" would be untrue
  const choose = React.useCallback((v: SlotChoice) => {
    setChoice(v);
    if (v.slot === null) setTaken(true);
  }, []);
  // the day's times are not known yet: a press now could ask for a full time
  const [known, setKnown] = React.useState(false);
  const { slots } = p;
  const load = React.useCallback(async (date: string) => {
    try {
      return await slots(date);
    } finally {
      setKnown(true);
    }
  }, [slots]);
  const [name, setName] = React.useState(p.name ?? "");
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState<BookFromCallResult | null>(null);
  const wa = useConfirmation(p.confirmation, p.callId);
  const said = saidWords(p.asked);
  const id = `bv-${p.callId.slice(0, 8)}`;
  // the form opens only on a press of "Book this visit": the keyboard (and a screen reader) lands on its first field, the name
  const nameRef = React.useRef<HTMLInputElement>(null);
  React.useEffect(() => nameRef.current?.focus(), []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy || !choice.slot || !known || wa.checking) return;
    setBusy(true);
    let r: BookFromCallResult;
    try {
      r = await p.book({ callId: p.callId, date: choice.date, slot: choice.slot, name, ...(wa.send === undefined ? {} : { sendConfirmation: wa.send }) });
    } catch {
      r = { ok: false, error: say(p.words, "today.err.generic") };
    }
    setBusy(false);
    setResult(r);
    if (r.ok) {
      p.onBooked?.([r.message, r.existing].filter(Boolean).join(" "));
      router.refresh();
    } else if (r.stale) router.refresh();
  };

  if (result?.ok) {
    return (
      <div role="status" data-part="book-visit-done" className="flex flex-col gap-1.5 rounded-xl border border-line bg-surface p-3">
        <p className="m-0 text-[15px] font-bold text-ink">{result.message}</p>
        {result.existing ? <p className="m-0 text-sm text-ink" data-part="book-visit-existing">{result.existing}</p> : null}
        <Link href={`${p.base}/visits`} className={`${quiet} self-start`}>
          {say(p.words, "calls6.outcome.visit.open")}
        </Link>
      </div>
    );
  }
  return (
    <form onSubmit={submit} data-part="book-visit-form" aria-label={say(p.words, "calls6.bv.book")} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-3">
      <p className="m-0 text-sm font-semibold text-ink">{say(p.words, "calls6.bv.saves")}</p>
      {said ? <p className="m-0 text-sm text-muted [overflow-wrap:anywhere]" data-part="book-visit-said">{say(p.words, "calls6.bv.said", { words: said })}</p> : null}
      {p.asked.at && !taken ? <p className="m-0 text-sm text-muted" data-part="book-visit-agreed">{say(p.words, "calls6.bv.agreed")}</p> : null}
      <div>
        <label htmlFor={`${id}-name`} className="mb-1.5 block text-sm font-semibold">
          {say(p.words, "calls6.bv.name")}
        </label>
        <input ref={nameRef} id={`${id}-name`} name="name" type="text" autoComplete="off" maxLength={120} value={name} placeholder={say(p.words, "calls6.bv.name.hint")} onChange={(e) => setName(e.target.value)} className={field} />
      </div>
      <SlotPicker words={p.words} lang={p.lang} min={todayInIndia(now)} value={choice} onChange={choose} load={load} idPrefix={id} wished={wished} />
      <ConfirmationBox words={p.words} c={wa} />
      {result && !result.ok ? (
        <p role="alert" className="m-0 text-sm font-medium text-red-text" data-part="book-visit-error">
          {result.error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy || !choice.slot || !known || wa.checking} className={primary}>
          {busy ? say(p.words, "calls6.bv.working") : say(p.words, "calls6.bv.confirm")}
        </button>
        <button type="button" onClick={p.onCancel} disabled={busy} className={quiet}>
          {say(p.words, "calls6.bv.cancel")}
        </button>
      </div>
    </form>
  );
}
