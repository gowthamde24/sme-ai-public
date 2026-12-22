"use client";

import { Camera } from "lucide-react";
import { unstable_rethrow } from "next/navigation";
import * as React from "react";

import type { Lang } from "@/i18n/lang";
import type { Knows } from "@/lib/api/assistant-knows";
import type { Refusal, SetupDraft, SetupField, SetupValue } from "@/lib/api/setup-draft";

import { KnowsList } from "../../knows/KnowsList";
import { btnMain, btnQuiet, fieldLabel, fieldTextarea } from "../../ui";
import { errorLine, okLine } from "../../visits/styles";
import { DictTextarea } from "../../voice-input/Dictatable";
import { makeT, type Words } from "../../words";
import { AskStep } from "./AskStep";
import { MAX_SETUP_TEXT, questionsOf, SETUP_FILE_ACCEPT, type Form, type OneGoActions, type Question } from "./logic";
import { sendFile } from "./send-file";

type Props = { base: string; lang: Lang; /** `wordsFor(lang, ONEGO_WORDS)` (./logic) */ words: Words; actions: OneGoActions; onDone: () => void; /** the business type has a catalogue page: only where "Add" beside "What you sell" goes on the last screen */ hasCatalogue?: boolean };
type Screen = { at: "tell" } | { at: "ask"; draft: SetupDraft; questions: Question[]; i: number } | { at: "done" };

/**
 * "Talk once, confirm" (22 Dec 2026): the owner tells about the business once (types, speaks or gives a photo), the API drafts the answers, and each one is confirmed, changed or skipped on its own screen; the last screen says what the phone
 * assistant knows now. An answer counts as saved only when the confirm said so. When the draft runs out (30 minutes) the first screen comes back with the same text or file; what was typed for a question and what was already saved are kept.
 * Everything lives in this component: leaving the page forgets what was not confirmed.
 */
export function OneGoStart({ base, lang, words, actions, onDone, hasCatalogue = false }: Props) {
  const t = makeT(words);
  const [screen, setScreen] = React.useState<Screen>({ at: "tell" });
  const [text, setText] = React.useState("");
  const [file, setFile] = React.useState<File | null>(null);
  const [reading, setReading] = React.useState(false);
  const [problem, setProblem] = React.useState<{ n: number; key: string } | null>(null);
  const [saved, setSaved] = React.useState<ReadonlySet<SetupField>>(new Set());
  const [kept, setKept] = React.useState<Partial<Record<SetupField, Form>>>({});
  const [last, setLast] = React.useState<SetupField | null>(null);
  const [knows, setKnows] = React.useState<Knows | null>(null);
  const [checking, setChecking] = React.useState(false);
  const lock = React.useRef(false);

  const say = (key: string) => setProblem((p) => ({ n: (p?.n ?? 0) + 1, key }));

  // each new screen takes the focus to its heading (not the first one: the page around it decides that)
  const heading = React.useRef<HTMLHeadingElement>(null);
  const place = screen.at === "ask" ? `ask ${screen.draft.draftId} ${screen.i}` : screen.at;
  const lastPlace = React.useRef(place);
  React.useEffect(() => {
    if (lastPlace.current === place) return;
    lastPlace.current = place;
    heading.current?.focus();
  }, [place]);

  async function finish(known: Knows | null) {
    setScreen({ at: "done" });
    if (known) return;
    setChecking(true);
    try {
      setKnows(await actions.knows());
    } catch (error) {
      unstable_rethrow(error);
      setKnows(null);
    } finally {
      setChecking(false);
    }
  }

  /** Sends the text or the file for a draft. `picked`: the file just chosen. */
  async function draft(kind: "text" | "file", picked: File | null = file) {
    if (lock.current) return;
    if (kind === "text" && text.trim() === "") return say("og.err.tell");
    if (kind === "file" && !picked) return;
    lock.current = true;
    setProblem(null);
    setReading(true);
    try {
      const out = kind === "file" && picked ? await sendFile(base, picked, lang) : await actions.draft({ text: text.trim(), language: lang });
      if (!out.ok) return say(`og.err.${out.code}`);
      const questions = questionsOf(out.draft, saved);
      setLast(null);
      if (questions.length === 0) await finish(knows);
      else setScreen({ at: "ask", draft: out.draft, questions, i: 0 });
    } catch (error) {
      unstable_rethrow(error);
      say("og.err.failed");
    } finally {
      lock.current = false;
      setReading(false);
    }
  }

  function next(from: Extract<Screen, { at: "ask" }>, known: Knows | null) {
    if (from.i + 1 < from.questions.length) setScreen({ ...from, i: from.i + 1 });
    else void finish(known);
  }

  async function confirm(from: Extract<Screen, { at: "ask" }>, field: SetupField, value: SetupValue, typed: Form | null): Promise<Refusal | null> {
    const asked = from.questions[from.i].field;
    try {
      const out = await actions.confirm({ draftId: from.draft.draftId, field, value });
      if (!out.ok) {
        if (out.code === "draft_expired") {
          if (typed) setKept((k) => ({ ...k, [asked]: typed }));
          setLast(null);
          setScreen({ at: "tell" });
          say("og.err.draft_expired");
        }
        return out.code;
      }
      setSaved((s) => new Set([...s, field]));
      setKept((k) => ({ ...k, [asked]: undefined }));
      setLast(field);
      setKnows(out.knows);
      next(from, out.knows);
      return null;
    } catch (error) {
      unstable_rethrow(error);
      return "failed";
    }
  }

  return (
    <section data-setup="onego" className="flex w-full min-w-0 max-w-2xl flex-col gap-4">
      {/* always here, so a screen reader hears it change */}
      <p role="status" className={last && screen.at !== "tell" ? `${okLine} m-0` : "sr-only"}>
        {reading ? t("og.tell.busy") : last && screen.at !== "tell" ? t("og.saved", { what: t(`og.f.${last}`) }) : ""}
      </p>

      {screen.at === "tell" ? (
        <form
          noValidate
          data-part="onego-tell"
          className="flex min-w-0 flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void draft("text");
          }}
        >
          <div>
            <h2 ref={heading} tabIndex={-1} className="m-0 font-display text-2xl font-semibold leading-tight text-ink outline-none">
              {t("og.tell.title")}
            </h2>
            <p className="m-0 mt-1 text-base text-muted">{t("og.tell.sub")}</p>
          </div>
          {problem ? (
            <p key={problem.n} id="og-tell-problem" role="alert" className={`${errorLine} m-0`}>
              {t(problem.key)}
            </p>
          ) : null}
          <div>
            <label htmlFor="og-tell" className={fieldLabel}>
              {t("og.tell.label")}
            </label>
            <DictTextarea id="og-tell" rows={6} maxLength={MAX_SETUP_TEXT} value={text} onChange={(e) => setText(e.target.value)} aria-describedby={problem ? "og-example og-tell-problem" : "og-example"} className={fieldTextarea} />
            <p id="og-example" className="m-0 mt-1.5 text-sm text-muted">
              {t("og.tell.example")}
            </p>
          </div>
          <button type="submit" aria-disabled={reading} className={`${btnMain} aria-disabled:opacity-60`}>
            {t("og.tell.go")}
          </button>
          {reading ? (
            <p aria-hidden="true" className="m-0 text-base text-muted">
              {t("og.tell.busy")}
            </p>
          ) : null}
          <p className="m-0 text-center text-base text-muted">{t("og.tell.or")}</p>
          <div className="flex min-w-0 flex-col gap-2">
            <label className={`${btnQuiet} relative cursor-pointer gap-2 py-2 text-center focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 ${reading ? "opacity-60" : ""}`}>
              <Camera className="size-5 shrink-0" aria-hidden="true" />
              {t("og.tell.photo")}
              <input
                type="file"
                accept={SETUP_FILE_ACCEPT}
                disabled={reading}
                aria-describedby="og-photo-help"
                className="sr-only"
                onChange={(e) => {
                  const picked = e.target.files?.[0] ?? null;
                  e.target.value = ""; // the same file can be chosen again
                  if (!picked) return;
                  setFile(picked);
                  void draft("file", picked);
                }}
              />
            </label>
            <p id="og-photo-help" className="m-0 text-sm text-muted">
              {t("og.tell.photo.help")}
            </p>
            {file && !reading ? (
              <div data-part="onego-file" className="flex min-w-0 flex-wrap items-center gap-3">
                <span className="min-w-0 text-base text-ink [overflow-wrap:anywhere]">{file.name}</span>
                <button type="button" onClick={() => void draft("file")} className={btnQuiet}>
                  {t("og.tell.again")}
                </button>
              </div>
            ) : null}
          </div>
        </form>
      ) : screen.at === "ask" ? (
        <AskStep
          key={place}
          question={screen.questions[screen.i]}
          kept={kept[screen.questions[screen.i].field]}
          n={screen.i + 1}
          total={screen.questions.length}
          t={t}
          heading={heading}
          onConfirm={(field, value, typed) => confirm(screen, field, value, typed)}
          onSkip={() => {
            setLast(null);
            next(screen, knows);
          }}
        />
      ) : (
        <div data-part="onego-done" className="flex min-w-0 flex-col gap-4">
          <div>
            <h2 ref={heading} tabIndex={-1} className="m-0 font-display text-2xl font-semibold leading-tight text-ink outline-none">
              {t("og.done.title")}
            </h2>
            <p className="m-0 mt-1 text-base text-muted">{saved.size > 0 ? t("og.done.saved", { n: saved.size }) : t("og.done.none")}</p>
          </div>
          {knows ? <KnowsList knows={knows} words={words} lang={lang} base={base} hasCatalogue={hasCatalogue} /> : <p className="m-0 text-base text-muted">{t(checking ? "og.done.loading" : "og.done.unread")}</p>}
          <button type="button" onClick={onDone} className={btnMain}>
            {t("og.done.finish")}
          </button>
        </div>
      )}
    </section>
  );
}
