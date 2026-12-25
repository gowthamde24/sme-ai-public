"use client";

import Link from "next/link";
import * as React from "react";

import { ANSWER_MAX, type OnCalls, type OpenQuestion, type SavedAnswer } from "@/lib/api/not-answered";
import type { CallLang } from "@/lib/assistant/types";
import type { NotAnsweredFail, Saved } from "@/lib/not-answered/source";

import type { PracticeError, PracticeFn } from "../assistant/TalkTraining";
import { alertBox, btnMain, btnQuiet, fieldHelp, fieldInput, fieldLabel, fieldTextarea, inlineLink, okBox, surface } from "../ui";
import { makeT, type Say, type Words } from "../words";

/**
 * "Questions I couldn't answer" (My assistant > Knowledge; owner, 25 Dec 2026): what customers asked on a call or on WhatsApp and the assistant did not know, in their words, without a name or number. One box each: the answer goes into the shop's notes, so the next caller gets it. "Try it" under
 * the list asks the assistant the way a practice call does (nothing is sent or kept). `when` is the server's text, so both sides draw the same.
 */
export type ShownQuestion = OpenQuestion & { when: string };
export type QuestionActions = { answer: (id: string, answer: string) => Promise<Saved<SavedAnswer>>; notNeeded: (id: string) => Promise<Saved<null>> };

/** The script the question is typed in decides the language it is asked in; Latin letters = the shop's own call language. */
export const langOfText = (text: string, fallback: CallLang): CallLang => (/[\u0c00-\u0c7f]/.test(text) ? "te" : /[\u0900-\u097f]/.test(text) ? "hi" : /[\u0c80-\u0cff]/.test(text) ? "kn" : fallback);

export function QuestionsNotAnswered({ words, initial, down = false, mock = false, actions, practice, language, priceListHref }: { words?: Words; initial: readonly ShownQuestion[]; /** the list could not be read */ down?: boolean; mock?: boolean; actions: QuestionActions; /** null = no "Try it" */ practice: PracticeFn | null; /** of a question typed in Latin letters */ language: CallLang; priceListHref: string }) {
  const t = makeT(words);
  const [items, setItems] = React.useState(initial);
  const [done, setDone] = React.useState<{ question: string; calls: OnCalls } | null>(null);
  const heading = React.useRef<HTMLHeadingElement>(null);
  const gone = (id: string, saved: { question: string; calls: OnCalls } | null) => {
    setItems((all) => all.filter((q) => q.id !== id));
    setDone(saved);
    heading.current?.focus(); // (the box the person was in is gone)
  };
  return (
    <section id="questions" data-part="not-answered" aria-labelledby="na-title" className={`${surface} flex flex-col gap-3`}>
      <h2 id="na-title" ref={heading} tabIndex={-1} className="font-display text-xl font-semibold outline-none">
        {t("na.title")}
      </h2>
      <p className={`${fieldHelp} !mt-0`}>{t("na.help")}</p>
      {done ? (
        <div role="status" className={`${okBox} !mt-0`}>
          <p className="m-0">{t("na.saved", { q: done.question })}</p>
          {done.calls === "price_list" || done.calls === "no_room" ? <p className="m-0 mt-1">{t(`na.saved.${done.calls}`)}</p> : null}
          {done.calls === "price_list" ? (
            <Link href={priceListHref} className={inlineLink}>
              {t("mya.k.pricelist.go")}
            </Link>
          ) : null}
        </div>
      ) : null}
      {down ? <p className={`${alertBox} !mt-0`}>{t("na.down")}</p> : items.length === 0 ? <p className="m-0 text-base text-muted">{t("na.none")}</p> : null}
      {items.length > 0 ? (
        <ul className="m-0 flex list-none flex-col gap-4 p-0">
          {items.map((q) => (
            <One key={q.id} q={q} t={t} actions={actions} priceListHref={priceListHref} gone={gone} />
          ))}
        </ul>
      ) : null}
      {practice ? <TryIt t={t} practice={practice} language={language} /> : null}
      {mock ? <p className={`${fieldHelp} !mt-0`}>{t("na.mock")}</p> : null}
    </section>
  );
}

function One({ q, t, actions, priceListHref, gone }: { q: ShownQuestion; t: Say; actions: QuestionActions; priceListHref: string; gone: (id: string, saved: { question: string; calls: OnCalls } | null) => void }) {
  const [text, setText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<NotAnsweredFail | null>(null);
  const run = async <T,>(act: () => Promise<Saved<T>>, then: (data: T) => void) => {
    setBusy(true);
    setError(null);
    const out = await act().catch((): Saved<T> => ({ ok: false, error: "down" }));
    setBusy(false);
    if (out.ok) then(out.data);
    else setError(out.error);
  };
  const from = q.sources.length === 2 ? "both" : (q.sources[0] ?? "call");
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-4 first:border-t-0 first:pt-0">
      <p className="m-0 text-base font-semibold [overflow-wrap:anywhere]">“{q.question}”</p>
      <p className="m-0 text-sm text-muted">
        {t(`na.from.${from}`)} · {q.when}
        {q.times > 1 ? ` · ${t("na.times", { n: q.times })}` : ""}
      </p>
      {q.note ? <p className="m-0 text-sm font-medium text-amber-text">{t(`na.note.${q.note}`)}</p> : null}
      <form
        className="flex flex-col gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!busy && text.trim().length > 1) void run(() => actions.answer(q.id, text), (d) => gone(q.id, { question: q.question, calls: d.calls }));
        }}
      >
        <label htmlFor={`na-${q.id}`} className={`${fieldLabel} !mb-0`}>
          {t("na.answer")}
        </label>
        <textarea id={`na-${q.id}`} rows={2} maxLength={ANSWER_MAX} value={text} onChange={(e) => setText(e.target.value)} aria-describedby={`na-${q.id}-h`} className={fieldTextarea} />
        <p id={`na-${q.id}-h`} className={`${fieldHelp} !mt-0`}>
          {t("na.answer.help")}
          {q.aboutPrice ? (
            <>
              {" "}
              {t("na.price")}{" "}
              <Link href={priceListHref} className={inlineLink}>
                {t("mya.k.pricelist.go")}
              </Link>
            </>
          ) : null}
        </p>
        {error ? (
          <p role="alert" className="m-0 text-sm text-red-text">
            {t(`na.err.${error}`)}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <button type="submit" disabled={busy || text.trim().length < 2} className={btnMain}>
            {t("na.save")}
          </button>
          <button type="button" disabled={busy} onClick={() => void run(() => actions.notNeeded(q.id), () => gone(q.id, null))} className={btnQuiet}>
            {t("na.notneeded")}
          </button>
        </div>
      </form>
    </li>
  );
}

function TryIt({ t, practice, language }: { t: Say; practice: PracticeFn; language: CallLang }) {
  const [text, setText] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [out, setOut] = React.useState<{ asked: string; reply: string } | { error: PracticeError } | null>(null);
  const ask = async () => {
    const asked = text.trim();
    if (busy || !asked) return;
    setBusy(true);
    setOut(null);
    const r = await practice(langOfText(asked, language), [{ who: "customer", text: asked }], null).catch(() => ({ ok: false as const, error: "down" as const }));
    setBusy(false);
    setOut(r.ok ? { asked, reply: r.data.reply } : { error: r.error });
  };
  return (
    <form
      data-part="not-answered-try"
      className="flex flex-col gap-2 border-t border-line pt-4"
      onSubmit={(e) => {
        e.preventDefault();
        void ask();
      }}
    >
      <label htmlFor="na-try" className={`${fieldLabel} !mb-0`}>
        {t("na.try")}
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <input id="na-try" value={text} maxLength={400} onChange={(e) => setText(e.target.value)} aria-describedby="na-try-h" className={`${fieldInput} min-w-0 flex-1 basis-60`} />
        <button type="submit" disabled={busy || !text.trim()} className={`${btnQuiet} min-h-12`}>
          {busy ? t("tt.practice.sending") : t("na.try.go")}
        </button>
      </div>
      <p id="na-try-h" className={`${fieldHelp} !mt-0`}>
        {t("na.try.help")}
      </p>
      <div aria-live="polite">
        {out && "reply" in out ? (
          <p className="m-0 text-base [overflow-wrap:anywhere]">
            <span className="font-semibold">{t("tt.practice.ai")}:</span> {out.reply}
          </p>
        ) : out ? (
          <p className="m-0 text-sm text-red-text">{t(`tt.practice.err.${out.error}`)}</p>
        ) : null}
      </div>
    </form>
  );
}
