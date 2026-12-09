"use client";

import * as React from "react";

import type { JobPatched } from "@/lib/api/jobs";
import { checkQualification, LIMITS, opsFor, type Condition, type Op, type QType, type Qualification, type Question, type Rule } from "@/lib/qualification/types";

import type { Reply } from "../../cc/kit";
import { fieldHelp, fieldInput, fieldLabel } from "../../ui";
import { jobBtnMain, jobBtnQuiet, jobCard, jobH2 } from "./types";

type T = (key: string, vars?: Record<string, string | number>) => string;
type Draft = { key: string; text: string; type: QType; options: string; unit: string; min: string; max: string };
type Cond = { question: string; op: Op | "yes" | "no"; value: string; picked: string[] };
const TYPES: readonly QType[] = ["choice", "number", "yesno", "text"];

const toDraft = (q: Question): Draft => ({ key: q.key, text: q.text, type: q.type, options: (q.options ?? []).join("\n"), unit: q.unit ?? "", min: q.min === undefined ? "" : String(q.min), max: q.max === undefined ? "" : String(q.max) });
function toQuestion(d: Draft): Question {
  const q: Question = { key: d.key, text: d.text, type: d.type };
  if (d.type === "choice") q.options = d.options.split("\n");
  if (d.type === "number") {
    if (d.unit.trim() !== "") q.unit = d.unit;
    if (d.min.trim() !== "" && Number.isFinite(Number(d.min))) q.min = Number(d.min);
    if (d.max.trim() !== "" && Number.isFinite(Number(d.max))) q.max = Number(d.max);
  }
  return q;
}
const toCond = (c: Condition, qs: readonly Question[]): Cond => {
  const q = qs.find((x) => x.key === c.question);
  if (q?.type === "yesno") return { question: c.question, op: c.value === true ? "yes" : "no", value: "", picked: [] };
  if (Array.isArray(c.value)) return { question: c.question, op: "in", value: "", picked: c.value.map(String) };
  return { question: c.question, op: c.op, value: String(c.value), picked: c.op === "equals" && q?.type === "choice" ? [String(c.value)] : [] };
};
function fromCond(c: Cond, qs: readonly Question[]): Condition {
  const q = qs.find((x) => x.key === c.question);
  if (q?.type === "yesno") return { question: c.question, op: "equals", value: c.op === "yes" };
  if (q?.type === "number") return { question: c.question, op: c.op as Op, value: Number(c.value) };
  return { question: c.question, op: "in", value: c.picked };
}
/** The questions a rule may use: not "a few words" (the answer is not a fixed word to compare). */
const ruled = (qs: readonly Question[]): Question[] => qs.filter((q) => q.type !== "text");

/**
 * "Questions to ask" on a job's page (C1's qualification.md; only for the jobs that talk to a customer: answer calls and speed to lead, and only where the API sends `qualification`): the owner writes up to 8 questions and, if they want,
 * ONE rule that marks a call "Good lead", "Not a fit" or "Not sure". The rule is decided by code from the answers, never by the assistant. The whole document is saved at once (Save); nothing is kept until then. Owner and Admin change it.
 */
export function JobQuestions({ initial, t, canChange, save }: { initial: Qualification; t: T; canChange: boolean; save: ((doc: Qualification | null) => Promise<Reply<JobPatched>>) | null }) {
  const [drafts, setDrafts] = React.useState<Draft[]>(() => initial.questions.map(toDraft));
  const [rule, setRule] = React.useState<{ on: boolean; match: "all" | "any"; conds: Cond[] }>(() => ({ on: initial.rule !== null, match: initial.rule?.match ?? "all", conds: (initial.rule?.conditions ?? []).map((c) => toCond(c, initial.questions)) }));
  const [busy, setBusy] = React.useState(false);
  const [said, setSaid] = React.useState<{ kind: "saved" | "error"; text: string } | null>(null);
  const questions = drafts.map(toQuestion);
  const usable = ruled(questions);
  const touch = () => setSaid(null);
  const setDraft = (i: number, p: Partial<Draft>) => (touch(), setDrafts((cur) => cur.map((d, j) => (j === i ? { ...d, ...p } : d))));
  const nextKey = () => {
    for (let n = 1; n <= 99; n++) if (!drafts.some((d) => d.key === `q${n}`)) return `q${n}`;
    return `q${drafts.length + 1}`;
  };
  const setCond = (i: number, p: Partial<Cond>) => (touch(), setRule((r) => ({ ...r, conds: r.conds.map((c, j) => (j === i ? { ...c, ...p } : c)) })));
  const firstCond = (): Cond => {
    const q = usable[0];
    return q ? { question: q.key, op: q.type === "yesno" ? "yes" : q.type === "number" ? "at_least" : "in", value: "", picked: [] } : { question: "", op: "in", value: "", picked: [] };
  };
  const doc = (): unknown => ({ questions, rule: rule.on && rule.conds.length > 0 ? ({ match: rule.match, conditions: rule.conds.map((c) => fromCond(c, questions)) } satisfies Rule) : null });
  const send = async () => {
    const checked = checkQualification(doc());
    if (!checked.ok) return setSaid({ kind: "error", text: `${t(`jobs.q.err.${checked.problem}`)}${checked.at === null ? "" : ` (${t("jobs.q.n", { n: checked.at + 1 })})`}` });
    if (!save) return;
    setBusy(true);
    setSaid(null);
    const r = await save(checked.doc).catch((): Extract<Reply<JobPatched>, { ok: false }> => ({ ok: false, error: t("jobs.q.err.key") } as never));
    setBusy(false);
    setSaid(r.ok ? { kind: "saved", text: t("jobs.q.saved") } : { kind: "error", text: r.error });
  };
  const off = !canChange || busy;
  return (
    <section data-part="job-questions" className={`${jobCard} flex flex-col gap-4`} aria-labelledby="jq-h">
      <div>
        <h2 id="jq-h" className={jobH2}>{t("jobs.q.title")}</h2>
        <p className="m-0 mt-1 text-sm text-muted">{t("jobs.q.sub")}</p>
      </div>
      {drafts.length === 0 ? <p data-part="job-questions-empty" className="m-0 text-[15px] text-muted">{t("jobs.q.empty")}</p> : null}
      <ol className="m-0 flex list-none flex-col gap-4 p-0">
        {drafts.map((d, i) => (
          <li key={d.key} data-question={d.key} className="flex flex-col gap-2 rounded-lg border border-line p-3">
            <div className="flex items-center justify-between gap-2">
              <strong className="text-[15px]">{t("jobs.q.n", { n: i + 1 })}</strong>
              {canChange ? (
                <button type="button" className={jobBtnQuiet} disabled={off} onClick={() => (touch(), setDrafts((cur) => cur.filter((_, j) => j !== i)), setRule((r) => ({ ...r, conds: r.conds.filter((c) => c.question !== d.key) })))}>
                  {t("jobs.q.remove")}
                </button>
              ) : null}
            </div>
            <label htmlFor={`jq-${d.key}-text`} className={fieldLabel}>{t("jobs.q.text")}</label>
            <input id={`jq-${d.key}-text`} className={fieldInput} value={d.text} maxLength={LIMITS.text} disabled={off} onChange={(e) => setDraft(i, { text: e.target.value })} />
            <label htmlFor={`jq-${d.key}-type`} className={fieldLabel}>{t("jobs.q.type")}</label>
            <select id={`jq-${d.key}-type`} className={fieldInput} value={d.type} disabled={off} onChange={(e) => setDraft(i, { type: e.target.value as QType })}>
              {TYPES.map((x) => (
                <option key={x} value={x}>{t(`jobs.q.type.${x}`)}</option>
              ))}
            </select>
            {d.type === "choice" ? (
              <>
                <label htmlFor={`jq-${d.key}-options`} className={fieldLabel}>{t("jobs.q.options")}</label>
                <textarea id={`jq-${d.key}-options`} className={`${fieldInput} min-h-24 py-2`} rows={4} value={d.options} disabled={off} onChange={(e) => setDraft(i, { options: e.target.value })} />
              </>
            ) : null}
            {d.type === "number" ? (
              <div className="grid gap-2 sm:grid-cols-3">
                <div>
                  <label htmlFor={`jq-${d.key}-unit`} className={fieldLabel}>{t("jobs.q.unit")}</label>
                  <input id={`jq-${d.key}-unit`} className={fieldInput} value={d.unit} maxLength={LIMITS.unit} disabled={off} onChange={(e) => setDraft(i, { unit: e.target.value })} />
                </div>
                <div>
                  <label htmlFor={`jq-${d.key}-min`} className={fieldLabel}>{t("jobs.q.min")}</label>
                  <input id={`jq-${d.key}-min`} className={fieldInput} inputMode="decimal" value={d.min} disabled={off} onChange={(e) => setDraft(i, { min: e.target.value })} />
                </div>
                <div>
                  <label htmlFor={`jq-${d.key}-max`} className={fieldLabel}>{t("jobs.q.max")}</label>
                  <input id={`jq-${d.key}-max`} className={fieldInput} inputMode="decimal" value={d.max} disabled={off} onChange={(e) => setDraft(i, { max: e.target.value })} />
                </div>
              </div>
            ) : null}
          </li>
        ))}
      </ol>
      {canChange && drafts.length < LIMITS.questions ? (
        <div>
          <button type="button" className={jobBtnQuiet} disabled={off} onClick={() => (touch(), setDrafts((cur) => [...cur, { key: nextKey(), text: "", type: "choice", options: "", unit: "", min: "", max: "" }]))}>
            {t("jobs.q.add")}
          </button>
        </div>
      ) : null}
      {usable.length > 0 ? (
        <div data-part="job-questions-rule" className="flex flex-col gap-3 border-t border-line pt-4">
          <label className="flex min-h-11 items-center gap-3 text-[15px] font-semibold text-ink">
            <input type="checkbox" className="size-5 accent-ink" checked={rule.on} disabled={off} onChange={(e) => (touch(), setRule((r) => ({ ...r, on: e.target.checked, conds: e.target.checked && r.conds.length === 0 ? [firstCond()] : r.conds })))} />
            {t("jobs.q.rule")}
          </label>
          <p className={`${fieldHelp} m-0`}>{t("jobs.q.rule.help")}</p>
          {rule.on ? (
            <>
              <select aria-label={t("jobs.q.match")} className={fieldInput} value={rule.match} disabled={off} onChange={(e) => (touch(), setRule((r) => ({ ...r, match: e.target.value as "all" | "any" })))}>
                <option value="all">{t("jobs.q.match.all")}</option>
                <option value="any">{t("jobs.q.match.any")}</option>
              </select>
              <ul className="m-0 flex list-none flex-col gap-3 p-0">
                {rule.conds.map((c, i) => {
                  const q = questions.find((x) => x.key === c.question);
                  const options = (q?.options ?? []).map((o) => o.trim()).filter((o) => o !== "");
                  return (
                    <li key={i} data-condition={i} className="flex flex-col gap-2 rounded-lg border border-line p-3">
                      <label htmlFor={`jc-${i}-q`} className={fieldLabel}>{t("jobs.q.cond.about")}</label>
                      <select id={`jc-${i}-q`} className={fieldInput} value={c.question} disabled={off} onChange={(e) => {
                        const nq = usable.find((x) => x.key === e.target.value);
                        setCond(i, { question: e.target.value, op: nq?.type === "yesno" ? "yes" : nq?.type === "number" ? "at_least" : "in", value: "", picked: [] });
                      }}>
                        {usable.map((x) => (
                          <option key={x.key} value={x.key}>{x.text.trim() || t("jobs.q.n", { n: drafts.findIndex((d) => d.key === x.key) + 1 })}</option>
                        ))}
                      </select>
                      {q?.type === "number" ? (
                        <div className="grid gap-2 sm:grid-cols-2">
                          <select aria-label={t("jobs.q.cond.op")} className={fieldInput} value={c.op} disabled={off} onChange={(e) => setCond(i, { op: e.target.value as Op })}>
                            {opsFor("number").filter((o) => o === "at_least" || o === "at_most").map((o) => (
                              <option key={o} value={o}>{t(`jobs.q.op.${o}`)}</option>
                            ))}
                          </select>
                          <input aria-label={t("jobs.q.cond.value")} className={fieldInput} inputMode="decimal" value={c.value} disabled={off} onChange={(e) => setCond(i, { value: e.target.value })} />
                        </div>
                      ) : q?.type === "yesno" ? (
                        <select aria-label={t("jobs.q.cond.op")} className={fieldInput} value={c.op} disabled={off} onChange={(e) => setCond(i, { op: e.target.value as "yes" | "no" })}>
                          <option value="yes">{t("jobs.q.op.yes")}</option>
                          <option value="no">{t("jobs.q.op.no")}</option>
                        </select>
                      ) : (
                        <fieldset className="m-0 flex flex-col gap-1 border-0 p-0">
                          <legend className={fieldLabel}>{t("jobs.q.op.in")}</legend>
                          {options.map((o) => (
                            <label key={o} className="flex min-h-11 items-center gap-3 text-[15px]">
                              <input type="checkbox" className="size-5 accent-ink" disabled={off} checked={c.picked.includes(o)} onChange={(e) => setCond(i, { picked: e.target.checked ? [...c.picked, o] : c.picked.filter((x) => x !== o) })} />
                              {o}
                            </label>
                          ))}
                        </fieldset>
                      )}
                      {canChange ? (
                        <div>
                          <button type="button" className={jobBtnQuiet} disabled={off || rule.conds.length <= 1} onClick={() => (touch(), setRule((r) => ({ ...r, conds: r.conds.filter((_, j) => j !== i) })))}>
                            {t("jobs.q.cond.remove")}
                          </button>
                        </div>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
              {canChange && rule.conds.length < LIMITS.conditions ? (
                <div>
                  <button type="button" className={jobBtnQuiet} disabled={off} onClick={() => (touch(), setRule((r) => ({ ...r, conds: [...r.conds, firstCond()] })))}>
                    {t("jobs.q.cond.add")}
                  </button>
                </div>
              ) : null}
            </>
          ) : null}
        </div>
      ) : null}
      {canChange ? (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className={jobBtnMain} disabled={off} onClick={() => void send()}>
            {busy ? t("jobs.q.saving") : t("jobs.q.save")}
          </button>
          {said ? (
            <p role={said.kind === "error" ? "alert" : "status"} data-part="job-questions-note" className={`m-0 text-[15px] font-semibold ${said.kind === "error" ? "text-red-text" : "text-green-text"}`}>{said.text}</p>
          ) : null}
        </div>
      ) : (
        <p className={`${fieldHelp} m-0`}>{t("jobs.q.owneronly")}</p>
      )}
    </section>
  );
}
