"use client";

import * as React from "react";

import type { Refusal, SetupAnswer, SetupField, SetupValue } from "@/lib/api/setup-draft";
import { formatRupeesShort } from "@/lib/money";

import { btnMain, btnQuiet } from "../../ui";
import { errorLine } from "../../visits/styles";
import type { Say } from "../../words";
import { Editor } from "./Editor";
import { formOf, hoursLines, readForm, type Form, type FormProblem, type Question } from "./logic";

/** The drafted value in plain words: one line, or a list. */
function plainLines(a: SetupAnswer, t: Say): string[] {
  switch (a.field) {
    case "hours":
      return hoursLines(a.value, t);
    case "items":
      return a.value.map((i) => i.name);
    case "never_promise":
      return a.value;
    case "prices":
      return a.value.map((p) => `${p.name}: ${formatRupeesShort(p.paise)}`);
    case "price_ranges":
      return a.value.map((p) => `${p.name}: ${p.from_paise === p.up_to_paise ? formatRupeesShort(p.from_paise) : t("knows.fact.range", { from: formatRupeesShort(p.from_paise), to: formatRupeesShort(p.up_to_paise) })}`);
    default:
      return [a.value];
  }
}

type Props = {
  question: Question;
  /** What was typed for this field before the draft ran out: the box opens with it. */
  kept?: Form;
  n: number;
  total: number;
  t: Say;
  heading: React.Ref<HTMLHeadingElement>;
  /** null = saved (this step is gone by then); else why not. */
  onConfirm: (field: SetupField, value: SetupValue, typed: Form | null) => Promise<Refusal | null>;
  onSkip: () => void;
};

/** One question: the drafted answer with "Yes, correct" and "Change", or "not told yet" with "Fill it in" and "Skip". The caller gives it a new `key` for each question. */
export function AskStep({ question, kept, n, total, t, heading, onConfirm, onSkip }: Props) {
  const { field, answer } = question;
  const [form, setForm] = React.useState<Form>(() => kept ?? formOf(question));
  const [editing, setEditing] = React.useState(kept !== undefined);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<{ n: number; text: string } | null>(null);
  const lock = React.useRef(false); // set before the first await: a double press never confirms twice
  const box = React.useRef<HTMLDivElement>(null);

  const say = (text: string) => setProblem((p) => ({ n: (p?.n ?? 0) + 1, text }));
  const problemText = (p: FormProblem) => t(`og.err.${p.why}`, "day" in p ? { day: t(`sv6.hours.${p.day}`) } : "n" in p ? { n: p.n } : {});

  function edit() {
    if (lock.current) return;
    setProblem(null);
    setEditing(true);
    // the box is on the screen after this draw
    requestAnimationFrame(() => box.current?.querySelector<HTMLElement>("input, textarea, select")?.focus());
  }

  async function confirm(to: SetupField, value: SetupValue, typed: Form | null) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setProblem(null);
    const refused = await onConfirm(to, value, typed);
    if (refused === null || refused === "draft_expired") return; // this step is leaving the screen: it stays locked
    lock.current = false;
    setBusy(false);
    say(`${t("og.err.notsaved")} ${t(`og.err.${refused}`)}`);
  }

  function save(e: React.FormEvent) {
    e.preventDefault();
    if (lock.current) return;
    const read = readForm(question, form);
    if (!read.ok) return say(problemText(read));
    void confirm(read.field, read.value, form);
  }

  const lines = answer ? plainLines(answer, t) : [];
  const errorId = problem ? "og-problem" : undefined;
  const wait = "aria-disabled:opacity-60";
  const skip = (
    <button type="button" aria-disabled={busy} onClick={() => !lock.current && onSkip()} className={`${btnQuiet} ${wait}`}>
      {t("og.skip")}
    </button>
  );
  const alert = problem ? (
    <p key={problem.n} id="og-problem" role="alert" className={`${errorLine} m-0`}>
      {problem.text}
    </p>
  ) : null;

  return (
    <div data-part="onego-ask" data-field={field} className="flex min-w-0 flex-col gap-4">
      <div>
        <p className="m-0 text-sm font-semibold text-muted">{t("og.step", { n, total })}</p>
        <h2 ref={heading} tabIndex={-1} className="m-0 font-display text-2xl font-semibold leading-tight text-ink outline-none [overflow-wrap:anywhere]">
          {t(`og.f.${field}`)}
        </h2>
      </div>

      {answer && !editing ? (
        lines.length === 1 ? (
          <p data-part="value" className="m-0 text-xl font-semibold text-ink [overflow-wrap:anywhere]">
            {lines[0]}
          </p>
        ) : (
          <ul data-part="value" className="m-0 flex list-disc flex-col gap-1 pl-5 text-lg text-ink [overflow-wrap:anywhere]">
            {lines.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        )
      ) : null}
      {answer?.words ? <p data-part="words" className="m-0 text-base text-muted [overflow-wrap:anywhere]">{t("og.said", { words: answer.words })}</p> : null}
      {answer ? null : <p data-part="missing" className="m-0 text-base text-muted">{t("og.missing")}</p>}

      {editing ? (
        <form onSubmit={save} noValidate className="flex min-w-0 flex-col gap-4">
          <div ref={box}>
            <Editor field={field} form={form} onChange={setForm} t={t} errorId={errorId} />
          </div>
          {alert}
          <div className="flex flex-col gap-3 sm:flex-row">
            <button type="submit" aria-disabled={busy} className={`${btnMain} ${wait}`}>
              {t(busy ? "og.saving" : "og.save")}
            </button>
            {skip}
          </div>
        </form>
      ) : (
        <>
          {answer ? <p className="m-0 text-base text-ink">{t("og.check")}</p> : null}
          {alert}
          <div className="flex flex-col gap-3 sm:flex-row">
            {answer ? (
              <button type="button" aria-disabled={busy} onClick={() => void confirm(answer.field, answer.value, null)} className={`${btnMain} ${wait}`}>
                {t(busy ? "og.saving" : "og.yes")}
              </button>
            ) : null}
            <button type="button" aria-disabled={busy} onClick={edit} className={answer ? `${btnQuiet} ${wait}` : btnMain}>
              {t(answer ? "og.change" : "og.fill")}
            </button>
            {/* an answer that cannot be saved must not hold the person here */}
            {!answer || problem ? skip : null}
          </div>
        </>
      )}
    </div>
  );
}
