"use client";

import { Pause, Play } from "lucide-react";
import * as React from "react";

import { CALL_LANG_NAMES, type CallLang } from "@/lib/assistant/types";
import { COPY_RULES, GENDERS, JOB_MAX, byVoice, examplesFor, type AnsweredLines, type CopyInput, type CopyRule, type CopyStart, type Gender, type MoreLines, type PausedBy, type Teammate } from "@/lib/employees/copy";
import { NAME_MAX, NEVER_SAY_LEN, NEVER_SAY_MAX, type Done, type Employee, type Refusal } from "@/lib/employees/types";

import { Radio, Tick } from "../../ds/Tick";
import { AskVoiceContext } from "../../today/ask/ask-store";
import { alertBox, btnMain, btnQuiet, fieldHelp, fieldInput, fieldLabel, surface } from "../../ui";
import { VoiceMic } from "../../voice-input/LazyVoiceMic";
import { makeT, type Words } from "../../words";
import { usePlayer } from "../page/usePlayer";
import { JobQuestions, questionBox, useJobQuestions, type AnswersKept, type QuestionActions } from "./JobQuestions";
import type { LineActions } from "./NumbersList";
import { ReadyScreen } from "./ReadyScreen";

/** A new one: what the screen after Create needs. Or one that is there (`edit`): the same form, filled in, with Save. */
export type CopyMode =
  | { edit?: undefined; lines: AnsweredLines | null; team: readonly Teammate[]; base: string; actions: CopyActions; paused?: PausedBy; more?: MoreLines; /** null = this business is not asked anything */ questions?: QuestionActions | null }
  | { edit: { employee: Employee; save: (input: CopyInput) => Promise<Done<Employee>>; onSaved: (e: Employee) => void } };
export type CopyActions = LineActions & { create: (id: string, input: CopyInput, changed: boolean) => Promise<Done<Employee>> };

const chipBtn = "inline-flex min-h-11 items-center rounded-lg border border-edge bg-surface px-3 py-2 text-left text-[15px] font-medium text-ink hover:bg-surface-2 aria-pressed:border-brand-edge aria-pressed:bg-brand-bg aria-pressed:text-brand-text";

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  const h = React.useId();
  return (
    <section aria-labelledby={h} data-part={`copy-step-${n}`} className={`${surface} flex flex-col gap-4`}>
      <h2 id={h} className="m-0 text-lg font-bold leading-snug text-ink">
        {n}. {title}
      </h2>
      {children}
    </section>
  );
}

/** The words of the job with one example sentence put in, or taken out again when it is there. */
export const withExample = (job: string, line: string): string => (job.includes(line) ? job.replace(line, "").replace(/ {2,}/g, " ").replace(/\n{2,}/g, "\n").trim() : job.trim() === "" ? line : `${job.trim()}\n${line}`);

/**
 * "New AI employee" as ONE short form (EMPLOYEE_COPY): what it should do, its name and voice (already suggested), what it must never say, Create. It is a copy of the main assistant, so nothing about the shop is asked again. The number comes after it
 * was tried (ReadyScreen): a copy is on at once. The id is minted once per opening, so a second press or a retry is never a second employee.
 */
export function CopyForm({ start, words, sampleEndpoint, ...mode }: { start: CopyStart; words: Words; sampleEndpoint: string } & CopyMode) {
  const old = mode.edit?.employee;
  const t = makeT(words);
  const fid = React.useId();
  const [id] = React.useState(() => crypto.randomUUID());
  const [job, setJob] = React.useState(old?.extraInstructions ?? "");
  const [gender, setGender] = React.useState<Gender>(old?.copy?.gender ?? start.gender);
  const [typed, setTyped] = React.useState<string | null>(old?.name ?? null); // null = still the suggested name
  const [picked, setPicked] = React.useState<Partial<Record<Gender, string>>>(old?.copy?.gender ? { [old.copy.gender]: old.voices[start.language] } : {});
  const [rules, setRules] = React.useState<readonly CopyRule[]>(COPY_RULES.filter((r) => old?.copy?.rules.includes(r)));
  const [never, setNever] = React.useState<readonly string[]>(old?.neverSay ?? []);
  const [word, setWord] = React.useState("");
  const [error, setError] = React.useState<Refusal | "no_name" | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [made, setMade] = React.useState<Employee | null>(null);
  const [saved, setSaved] = React.useState<string | null>(null); // what the last Save wrote
  const jobBox = React.useRef<HTMLTextAreaElement>(null);
  const nameBox = React.useRef<HTMLInputElement>(null);
  const running = React.useRef(false);
  const lost = React.useRef<string | null>(null); // what was sent when an answer never came
  const player = usePlayer();
  const asks = useJobQuestions(job, (!mode.edit && mode.questions) || null);
  const [kept, setKept] = React.useState<AnswersKept | null>(null); // the answers, for the screen after Create
  const fix = React.useRef<string | null>(null); // the question whose answer was refused: its box, once it can be typed in again
  React.useEffect(() => {
    if (fix.current === null || busy) return;
    document.getElementById(questionBox(fid, fix.current))?.focus();
    fix.current = null;
  }, [busy, fid]);
  const hasMic = React.useContext(AskVoiceContext) !== null;

  const name = typed ?? start.names[gender][0] ?? "";
  const voices = start.voices.filter((v) => v.gender === gender);
  const voice = voices.find((v) => v.id === picked[gender]) ?? voices.find((v) => v.suggested) ?? voices[0] ?? null;
  const language = CALL_LANG_NAMES[start.language as CallLang] ?? start.language;
  const examples = examplesFor(start.businessType).map((e) => t(`emp.copy.ex.${e}`));
  const main = start.main.name;
  const jobTitle = old ? t("emp.copy.job.edit", { name: old.name }) : t("emp.copy.job.h");

  if (made && !mode.edit)
    return <ReadyScreen employee={made} mainName={main} language={start.language} lines={mode.lines} team={[...mode.team, { id: made.id, name: made.name, isDefault: false, on: true, gender: made.copy?.gender ?? gender }]} words={words} base={mode.base} actions={mode.actions} paused={mode.paused} more={mode.more} answers={kept} />;

  const now = (neverSay: readonly string[]): CopyInput => ({ name: name.trim(), gender, voiceId: voice?.id ?? null, job: job.trim(), neverSay, rules });

  const addWord = (): readonly string[] => {
    const w = word.trim();
    if (!w || never.length >= NEVER_SAY_MAX) return never;
    const next = never.some((x) => x.toLowerCase() === w.toLowerCase()) ? never : [...never, w];
    setNever(next);
    setWord("");
    return next;
  };
  const create = async () => {
    if (running.current) return;
    if (!name.trim()) {
      setError("no_name");
      nameBox.current?.focus();
      return;
    }
    running.current = true;
    player.stop();
    setBusy(true);
    setError(null);
    const answers = asks.answered ? await asks.save() : { kept: null };
    if ("stop" in answers) {
      fix.current = answers.stop;
      running.current = false;
      fix.current = answers.stop;
      setBusy(false);
      return;
    }
    setKept(answers.kept);
    // a word typed and not added yet is meant too
    const input = now(addWord());
    const sent = JSON.stringify(input);
    const out = await (mode.edit ? mode.edit.save(input) : mode.actions.create(id, input, lost.current !== null && lost.current !== sent)).catch(() => ({ ok: false as const, error: "unavailable" as const }));
    running.current = false;
    setBusy(false);
    if (out.ok && mode.edit) {
      setSaved(sent);
      return mode.edit.onSaved(out.data);
    }
    if (out.ok) return setMade(out.data);
    if (out.error === "unavailable") lost.current ??= sent;
    setError(out.error);
  };

  return (
    <form
      data-part="copy-form"
      onSubmit={(e) => {
        e.preventDefault();
        void create();
      }}
      className="flex max-w-2xl flex-col gap-4"
    >
      <div data-part="copy-knows">
        {old ? null : <p className="m-0 text-lg font-bold text-ink">{t("emp.copy.knows")}</p>}
        <p className="m-0 mt-1 text-[15px] text-muted">{t("emp.copy.knows.d", { main })}</p>
      </div>

      <Step n={1} title={jobTitle}>
        <div>
          <p id={`${fid}-job-h`} className={`${fieldHelp} mb-2 mt-0`}>
            {t(hasMic ? "emp.copy.job.speak" : "emp.copy.job.type")}
          </p>
          <div className="flex items-start gap-2">
            <textarea ref={jobBox} rows={4} data-voice="allow" aria-label={jobTitle} aria-describedby={`${fid}-job-h ${fid}-job-n`} value={job} maxLength={JOB_MAX} disabled={busy} onChange={(e) => setJob(e.target.value)} className={`${fieldInput} min-w-0 flex-1 py-2`} />
            <VoiceMic target={jobBox} size="icon" />
          </div>
        </div>
        <div>
          <p className="m-0 mb-2 text-sm font-semibold text-ink">{t("emp.copy.ex.h")}</p>
          <div className="flex flex-col gap-2" data-part="copy-examples">
            {examples.map((line) => (
              <button key={line} type="button" aria-pressed={job.includes(line)} disabled={busy || withExample(job, line).length > JOB_MAX} onClick={() => setJob(withExample(job, line))} className={chipBtn}>
                {line}
              </button>
            ))}
          </div>
        </div>
        <p id={`${fid}-job-n`} className="m-0 text-sm text-muted">
          {t(byVoice("emp.copy.job.note", gender))}
        </p>
        {!mode.edit && mode.questions ? <JobQuestions fid={fid} state={asks} words={words} busy={busy} /> : null}
      </Step>

      <Step n={2} title={t("emp.copy.name.h")}>
        <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
          <legend className="sr-only">{t("emp.copy.gender")}</legend>
          <div className="flex flex-wrap gap-x-6">
            {GENDERS.map((g) => (
              <Radio
                key={g}
                name="copy-gender"
                label={t(g === "female" ? "vc.woman" : "vc.man")}
                checked={gender === g}
                onChange={() => {
                  player.stop();
                  setGender(g);
                }}
              />
            ))}
          </div>
        </fieldset>
        <div>
          <label htmlFor={`${fid}-name`} className={fieldLabel}>
            {t("emp.copy.name")}
          </label>
          <input ref={nameBox} id={`${fid}-name`} value={name} maxLength={NAME_MAX} disabled={busy} autoComplete="off" aria-invalid={error === "no_name" || error === "name_taken" || undefined} onChange={(e) => (setTyped(e.target.value), setError(null))} className={`${fieldInput} max-w-sm`} />
          {start.names[gender].length > 1 ? (
            <div role="group" aria-label={t("emp.copy.names")} className="mt-2 flex flex-wrap gap-2">
              {start.names[gender].map((n) => (
                <button key={n} type="button" disabled={busy} aria-pressed={name === n} onClick={() => (setTyped(n === start.names[gender][0] ? null : n), setError(null))} className={chipBtn}>
                  {n}
                </button>
              ))}
            </div>
          ) : null}
        </div>
        {voice ? (
          <div>
            <label htmlFor={`${fid}-voice`} className={fieldLabel}>
              {t("emp.copy.voice")}
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <select
                id={`${fid}-voice`}
                value={voice.id}
                disabled={busy}
                aria-describedby={`${fid}-voice-h`}
                onChange={(e) => {
                  player.stop();
                  setPicked({ ...picked, [gender]: e.target.value });
                }}
                className={`${fieldInput} max-w-60`}
              >
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
              <button type="button" data-part="copy-hear" aria-pressed={player.playing === voice.id} onClick={() => player.playUrl(voice.id, `${sampleEndpoint}?id=${encodeURIComponent(voice.id)}`)} className={`${btnQuiet} gap-2`}>
                {player.playing === voice.id ? <Pause aria-hidden="true" className="size-4" /> : <Play aria-hidden="true" className="size-4" />}
                {t(player.playing === voice.id ? "vt.stop" : "emp.copy.hear")}
              </button>
            </div>
            <p id={`${fid}-voice-h`} className={fieldHelp}>
              {t("emp.copy.voice.lang", { language: CALL_LANG_NAMES[voice.language as CallLang] ?? language })}
            </p>
            {player.problem ? (
              <p role="alert" className={`${alertBox} mt-2`}>
                {t("emp.page.voice.play_failed")}
              </p>
            ) : null}
          </div>
        ) : (
          <p className="m-0 text-[15px] text-ink">{t("emp.copy.voice.none")}</p>
        )}
      </Step>

      <Step n={3} title={t("emp.copy.never.h")}>
        <p className="m-0 text-[15px] text-muted">{t("emp.copy.never.shop", { main })}</p>
        {start.rules.length > 0 ? (
          <fieldset className="m-0 min-w-0 border-0 p-0" disabled={busy}>
            <legend className="sr-only">{t("emp.copy.never.h")}</legend>
            {start.rules.map((r) => (
              <Tick key={r} label={t(`emp.copy.rule.${r}`)} checked={rules.includes(r)} onChange={(e) => setRules(e.target.checked ? [...rules, r] : rules.filter((x) => x !== r))} />
            ))}
          </fieldset>
        ) : null}
        <div>
          <label htmlFor={`${fid}-word`} className={fieldLabel}>
            {t("emp.copy.never.word")}
          </label>
          <div className="flex items-center gap-2">
            <input
              id={`${fid}-word`}
              value={word}
              maxLength={NEVER_SAY_LEN}
              disabled={busy || never.length >= NEVER_SAY_MAX}
              autoComplete="off"
              aria-describedby={`${fid}-word-h`}
              onChange={(e) => setWord(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter" || e.nativeEvent.isComposing) return;
                e.preventDefault(); // Enter adds the word; it never creates the employee
                addWord();
              }}
              className={`${fieldInput} min-w-0 max-w-sm flex-1`}
            />
            <button type="button" disabled={busy || !word.trim()} onClick={() => addWord()} className={btnQuiet}>
              {t("emp.wiz.never.add")}
            </button>
          </div>
          <p id={`${fid}-word-h`} className={fieldHelp}>
            {t("emp.copy.never.eg")}
          </p>
          {never.length > 0 ? (
            <ul data-part="copy-never" className="m-0 mt-2 flex list-none flex-wrap gap-2 p-0">
              {never.map((w) => (
                <li key={w}>
                  <button type="button" disabled={busy} aria-label={t("emp.copy.never.remove", { word: w })} onClick={() => setNever(never.filter((x) => x !== w))} className={`${chipBtn} gap-2`}>
                    <span className="min-w-0 break-words">{w}</span>
                    <span aria-hidden="true">×</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </Step>

      <div className="flex flex-col gap-3">
        {old ? null : (
          <p id={`${fid}-what`} data-part="copy-what" className="m-0 text-[15px] text-ink">
            {t(byVoice("emp.copy.create.what", gender))}
          </p>
        )}
        {error ? (
          <p role="alert" data-part="copy-error" className={`${alertBox} m-0`}>
            {t(error === "no_name" ? "emp.copy.err.name" : error === "unavailable" ? (old ? "emp.copy.err.save" : "emp.copy.err.lost") : `emp.err.${error}`)}
          </p>
        ) : null}
        <button type="submit" disabled={busy} aria-describedby={old ? undefined : `${fid}-what`} data-part="copy-create" className={`${btnMain} self-start max-sm:w-full`}>
          {old ? t("emp.page.save") : busy ? t("emp.copy.creating") : name.trim() ? t("emp.copy.create", { name: name.trim() }) : t("emp.copy.create.plain")}
        </button>
        {old ? (
          <p role="status" data-part="copy-saved" className="m-0 text-[15px] font-semibold text-green-text empty:hidden">
            {saved !== null && !word.trim() && saved === JSON.stringify(now(never)) ? t("emp.page.saved") : ""}
          </p>
        ) : null}
      </div>
    </form>
  );
}
