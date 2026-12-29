"use client";

import * as React from "react";

import type { AnswerResult, JobAnswer, JobQuestion } from "@/lib/employees/questions";
import type { Done } from "@/lib/employees/types";

import { alertBox, btnQuiet, fieldHelp, fieldInput, fieldLabel } from "../../ui";
import { makeT, type Words } from "../../words";
import { GROUPED } from "@/lib/grouped-commas";

export type QuestionActions = { ask: (job: string) => Promise<readonly JobQuestion[]>; save: (answers: readonly JobAnswer[]) => Promise<Done<readonly AnswerResult[]>> };
/** What the screen after Create says about the answers: kept and told on calls, kept but an amount or a too long note stays out of calls, or not kept. */
export type AnswersKept = "saved" | "amount" | "room" | "lost";
type Typed = { text: string; rupees: string };
const NOTHING: Typed = { text: "", rupees: "" };
const WAIT_MS = 900;
const TEXT_MAX = 300;
const ITEM_MAX = 120;

const rupeesOf = (s: string): number | null => {
  const g = s.replace(/(\d)\s+(?=\d)/g, "$1_").replace(/^\s*rs\.?|\/-\s*$|[\s₹]/gi, "");
  const n = g.replace(/[,_]/g, "");
  return GROUPED.test(g) && /^\d{1,9}$/.test(n) && Number(n) >= 1 && Number(n) <= 100_000_000 ? Number(n) : null;
};

/**
 * The short questions this job needs and the business has not told yet (EMPLOYEE_QUESTIONS): asked a moment after the last word of the job. What is typed stays when the job changes; a question that was skipped does not come back. Answers are saved BEFORE the
 * employee is made, so a refused one can be put right at its box; when no answer comes from the server the employee is made all the same and the next screen says so.
 */
export function useJobQuestions(job: string, actions: QuestionActions | null) {
  const [found, setFound] = React.useState<readonly JobQuestion[]>([]);
  const [typed, setTyped] = React.useState<Readonly<Record<string, Typed>>>({});
  const [skipped, setSkipped] = React.useState<readonly string[]>([]);
  const [problems, setProblems] = React.useState<Readonly<Record<string, string>>>({});
  const typedNow = React.useRef(typed);
  const kept = React.useRef<{ sent: string; how: AnswersKept } | null>(null);
  const ask = React.useRef(actions?.ask);
  React.useEffect(() => {
    typedNow.current = typed;
    ask.current = actions?.ask;
  });
  const wanted = job.trim();
  const on = actions !== null;
  React.useEffect(() => {
    if (!on) return;
    let gone = false;
    const timer = setTimeout(
      async () => {
        const next = wanted === "" ? [] : await (ask.current?.(wanted) ?? Promise.resolve([])).catch(() => []);
        if (gone) return;
        setFound((old) => {
          const mine = old.filter((q) => hasWords(typedNow.current[q.code]));
          return [...mine, ...next.filter((q) => !mine.some((m) => m.code === q.code))].slice(0, 3);
        });
      },
      wanted === "" ? 0 : WAIT_MS,
    );
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [wanted, on]);

  const shown = found.filter((q) => !skipped.includes(q.code));
  /** null = go on and make the employee; else the code of the first box to put right. */
  const save = async (): Promise<{ stop: string } | { kept: AnswersKept | null }> => {
    const given = shown.filter((q) => hasWords(typed[q.code]));
    if (!actions || given.length === 0) return { kept: null };
    const half = given.filter((q) => q.kind === "price" && (!typed[q.code].text.trim() || rupeesOf(typed[q.code].rupees) === null));
    if (half.length > 0) {
      setProblems(Object.fromEntries(half.map((q) => [q.code, "price"])));
      return { stop: half[0].code };
    }
    const answers = given.map((q): JobAnswer => (q.kind === "price" ? { code: q.code, item: typed[q.code].text.trim(), rupees: rupeesOf(typed[q.code].rupees) as number } : { code: q.code, answer: typed[q.code].text.trim() }));
    const sent = JSON.stringify(answers);
    if (kept.current?.sent === sent) return { kept: kept.current.how }; // Create pressed again after they were saved
    setProblems({});
    const out = await actions.save(answers).catch(() => ({ ok: false as const, error: "unavailable" as const }));
    if (!out.ok) return { kept: "lost" };
    const refused = out.data.filter((r) => !r.saved);
    if (refused.length > 0) {
      setProblems(Object.fromEntries(refused.map((r) => [r.code, r.reason ?? "not_saved"])));
      return { stop: refused[0].code };
    }
    const how: AnswersKept = out.data.some((r) => r.calls === "no_room") ? "room" : out.data.some((r) => r.calls === "price_list") ? "amount" : "saved";
    kept.current = { sent, how };
    return { kept: how };
  };
  return {
    shown,
    /** Is there anything to save before the employee is made? */
    answered: shown.some((q) => hasWords(typed[q.code])),
    typed,
    problems,
    save,
    type: (code: string, part: Partial<Typed>) => {
      setTyped((old) => ({ ...old, [code]: { ...(old[code] ?? NOTHING), ...part } }));
      setProblems((old) => Object.fromEntries(Object.entries(old).filter(([c]) => c !== code)));
    },
    skip: (code: string) => setSkipped((old) => [...old, code]),
  };
}
const hasWords = (t: Typed | undefined): boolean => t !== undefined && (t.text.trim() !== "" || t.rupees.trim() !== "");

export const questionBox = (fid: string, code: string): string => `${fid}-q-${code}`;

export function JobQuestions({ fid, state, words, busy }: { fid: string; state: ReturnType<typeof useJobQuestions>; words: Words; busy: boolean }) {
  const t = makeT(words);
  const { shown, typed, problems } = state;
  const head = React.useRef<HTMLParagraphElement>(null);
  // every key with a sentence of its own; a word this app does not know is "could not be saved"
  const problem = (code: string): string => t(`emp.q.err.${["empty", "not_allowed", "not_for_schools", "notes_full", "price", "only_owner"].includes(problems[code]) ? problems[code] : "not_saved"}`);
  return (
    <div aria-live="polite">
      {shown.length > 0 ? (
        <div role="group" aria-labelledby={`${fid}-q-h`} aria-describedby={`${fid}-q-d`} data-part="copy-questions" className="flex flex-col gap-4 rounded-xl border border-line bg-surface-2 p-4">
          <div>
            <p ref={head} tabIndex={-1} id={`${fid}-q-h`} className="m-0 text-base font-bold text-ink outline-none">
              {t("emp.q.h")}
            </p>
            <p id={`${fid}-q-d`} className="m-0 mt-1 text-[15px] text-muted">
              {t("emp.q.d")}
            </p>
          </div>
          {shown.map((q) => {
            const box = questionBox(fid, q.code);
            const now = typed[q.code] ?? NOTHING;
            const wrong = problems[q.code] !== undefined;
            return (
              <div key={q.code} data-part={`copy-q-${q.code}`} className="flex min-w-0 flex-col gap-1">
                <label htmlFor={box} className={`${fieldLabel} break-words`}>
                  {q.question}
                </label>
                <div className="flex flex-wrap items-center gap-2">
                  <input id={box} value={now.text} maxLength={q.kind === "price" ? ITEM_MAX : TEXT_MAX} disabled={busy} autoComplete="off" placeholder={q.example} aria-invalid={wrong || undefined} aria-describedby={wrong ? `${box}-e` : undefined} onChange={(e) => state.type(q.code, { text: e.target.value })} className={`${fieldInput} min-w-0 flex-1 basis-48`} />
                  {q.kind === "price" ? (
                    <input value={now.rupees} inputMode="numeric" maxLength={14} disabled={busy} autoComplete="off" aria-label={t("emp.q.rupees")} placeholder={t("emp.q.rupees")} aria-invalid={wrong || undefined} aria-describedby={wrong ? `${box}-e` : undefined} onChange={(e) => state.type(q.code, { rupees: e.target.value })} className={`${fieldInput} min-w-0 max-w-40 flex-1 basis-32`} />
                  ) : null}
                  <button
                    type="button"
                    disabled={busy}
                    aria-label={t("emp.q.skip.name", { question: q.question })}
                    onClick={() => {
                      const rest = shown.filter((x) => x.code !== q.code);
                      if (rest.length > 0) head.current?.focus(); // the pressed button is gone: the keyboard stays in the group
                      state.skip(q.code);
                    }}
                    className={btnQuiet}
                  >
                    {t("emp.q.skip")}
                  </button>
                </div>
                {q.kind === "price" ? <p className={`${fieldHelp} m-0`}>{t("emp.q.price.where")}</p> : null}
                {wrong ? (
                  <p role="alert" id={`${box}-e`} className={`${alertBox} m-0`}>
                    {problem(q.code)}
                  </p>
                ) : null}
              </div>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
