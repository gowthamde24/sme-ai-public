"use client";

import { Camera } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import type { Lang } from "@/i18n/lang";
import type { Knows } from "@/lib/api/assistant-knows";
import type { Refusal, SetupField } from "@/lib/api/setup-draft";

import { KnowsList } from "../../knows/KnowsList";
import { btnMain, btnQuiet, fieldLabel, fieldTextarea, surfaceFlat, warnBox } from "../../ui";
import { errorLine } from "../../visits/styles";
import { DictTextarea } from "../../voice-input/Dictatable";
import { makeT, type Words } from "../../words";
import { MAX_SETUP_TEXT, rowsOf, SETUP_FILE_ACCEPT, type OneGoActions, type ProfileNow, type Row, type Saved, type Told } from "./logic";
import { ReviewStep, SignInAgain } from "./ReviewStep";
import { sendFile } from "./send-file";

type Props = {
  base: string;
  lang: Lang;
  /** `wordsFor(lang, ONEGO_WORDS)` (./logic) */ words: Words;
  actions: OneGoActions;
  onDone: () => void;
  /** the business type has a catalogue page: only where "Add" beside "What you sell" goes on the last screen */ hasCatalogue?: boolean;
  /** the name and the town the page read from the business profile: not asked again when the assistant's own list does not say them (it knows "name and town" only together) */ profile?: ProfileNow | null;
  /** the API has no draft (an older API, 404): the page takes this start away and the step-by-step questions stay; without it the refusal is said here */ onUnavailable?: () => void;
  /** the person is the Owner: only the Owner may set amounts, so only the Owner is sent to change prices (an Admin is not) */ owner?: boolean;
};
type Screen = { at: "tell" } | { at: "review"; draftId: string; rows: Row[]; fromFile: boolean; cut: boolean; total?: number; ownerOnly?: readonly SetupField[] } | { at: "done"; /** names of answers that were not saved */ left: string[]; /** all that was told was there already */ same: boolean };

/**
 * "Talk once, confirm" (22 Dec 2026), three screens: the owner tells about the business once (types, speaks or gives a photo); the API's drafted answers are looked over on ONE page and saved with one button (ReviewStep); the last screen says what
 * the phone assistant knows now. An answer counts as saved only when its confirm said so. When the draft runs out (30 minutes), or the sign-in does, what was typed stays. Everything lives in this component: leaving the page forgets what was not
 * confirmed.
 */
export function OneGoStart({ base, lang, words, actions, onDone, hasCatalogue = false, profile = null, onUnavailable, owner = true }: Props) {
  const t = makeT(words);
  const [screen, setScreen] = React.useState<Screen>({ at: "tell" });
  const [text, setText] = React.useState("");
  const [file, setFile] = React.useState<File | null>(null);
  const [reading, setReading] = React.useState(false);
  const [problem, setProblem] = React.useState<{ n: number; key: string } | null>(null);
  const [saved, setSaved] = React.useState<readonly Saved[]>([]);
  const [kept, setKept] = React.useState<readonly Row[]>([]);
  const [choosing, setChoosing] = React.useState(false);
  const [knows, setKnows] = React.useState<Knows | null>(null);
  const [checking, setChecking] = React.useState(false);
  const known = React.useRef<Knows | null>(null); // the last read, also between two confirms of one press
  const [skipped, setSkipped] = React.useState(0); // list entries the API left as they were, already on another list (C1 #1710): told on the last screen, never silently
  const lock = React.useRef(false);

  const say = (key: string) => setProblem((p) => ({ n: (p?.n ?? 0) + 1, key }));

  // each new screen takes the focus to its heading (not the first one: the page around it decides that)
  const heading = React.useRef<HTMLHeadingElement>(null);
  const place = screen.at;
  const lastPlace = React.useRef(place);
  React.useEffect(() => {
    if (lastPlace.current === place) return;
    lastPlace.current = place;
    heading.current?.focus();
  }, [place]);

  const choice = React.useRef<HTMLParagraphElement>(null);
  React.useEffect(() => {
    if (choosing) choice.current?.focus();
  }, [choosing]);

  const read = () => actions.knows().catch(() => null);

  async function finish(left: string[], same = false) {
    setScreen({ at: "done", left, same });
    setKnows(known.current);
    if (known.current) return;
    setChecking(true);
    setKnows(await read());
    setChecking(false);
  }

  /** Sends the text or the file for a draft. `picked`: the file just chosen. */
  async function draft(kind: "text" | "file", picked: File | null = file) {
    if (lock.current) return;
    setChoosing(false);
    if (kind === "text" && text.trim() === "") return say("og.err.tell");
    if (kind === "file" && !picked) return;
    lock.current = true;
    setProblem(null);
    setReading(true);
    try {
      // what the assistant knows already is not asked again; when it cannot be told, everything is shown
      const [now, out] = await Promise.all([read(), kind === "file" && picked ? sendFile(base, picked, lang) : actions.draft({ text: text.trim(), language: lang })]);
      known.current = now;
      if (!out.ok) return out.code === "unavailable" && onUnavailable ? onUnavailable() : say(`og.err.${out.code}`);
      const rows = rowsOf(out.draft, now, saved, kept, profile);
      if (rows.length === 0) await finish([], true);
      else setScreen({ at: "review", draftId: out.draft.draftId, rows, fromFile: kind === "file", cut: out.draft.itemsCut === true && rows.some((r) => r.question.field === "items"), total: out.draft.itemsTotal, ownerOnly: out.draft.ownerOnly });
    } catch {
      say("og.err.failed");
    } finally {
      lock.current = false;
      setReading(false);
    }
  }

  async function send(draftId: string, part: Told): Promise<Refusal | null> {
    try {
      const out = await actions.confirm({ draftId, field: part.field, value: part.value });
      if (!out.ok) return out.code;
      known.current = out.knows;
      const n = out.skipped;
      if (typeof n === "number" && n > 0) setSkipped((s) => s + n);
      return null;
    } catch {
      return "failed";
    }
  }

  return (
    <section data-setup="onego" className="flex w-full min-w-0 max-w-2xl flex-col gap-4">
      {/* always here, so a screen reader hears it change */}
      <p role="status" className="sr-only">
        {reading ? t("og.tell.busy") : ""}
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
          {problem?.key === "og.err.signed_out" ? <SignInAgain base={base} t={t} /> : null}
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
                  setProblem(null);
                  // only one of the two is read: the person says which, the typed text is never left out in silence
                  if (text.trim() !== "") setChoosing(true);
                  else void draft("file", picked);
                }}
              />
            </label>
            <p id="og-photo-help" className="m-0 text-sm text-muted">
              {t("og.tell.photo.help")}
            </p>
            {choosing && file ? (
              <div data-part="onego-choose" role="group" aria-labelledby="og-choose" className={`${surfaceFlat} flex min-w-0 flex-col gap-3`}>
                <p id="og-choose" ref={choice} tabIndex={-1} className="m-0 text-base font-semibold text-ink outline-none">
                  {t("og.choose")}
                </p>
                <span className="min-w-0 text-base text-muted [overflow-wrap:anywhere]">{file.name}</span>
                <button type="button" onClick={() => void draft("file")} className={btnQuiet}>
                  {t("og.choose.file")}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setFile(null);
                    void draft("text");
                  }}
                  className={btnQuiet}
                >
                  {t("og.choose.text")}
                </button>
              </div>
            ) : file && !reading ? (
              <div data-part="onego-file" className="flex min-w-0 flex-wrap items-center gap-3">
                <span className="min-w-0 text-base text-ink [overflow-wrap:anywhere]">{file.name}</span>
                <button type="button" onClick={() => void draft("file")} className={btnQuiet}>
                  {t("og.tell.again")}
                </button>
              </div>
            ) : null}
          </div>
        </form>
      ) : screen.at === "review" ? (
        <ReviewStep
          start={screen.rows}
          fromFile={screen.fromFile}
          cut={screen.cut}
          total={screen.total}
          ownerOnly={screen.ownerOnly}
          base={base}
          t={t}
          heading={heading}
          send={(part) => send(screen.draftId, part)}
          onSaved={(one) => setSaved((all) => [...all.filter((s) => s.field !== one.field), one])}
          onExpired={(changed) => {
            setKept(changed);
            setScreen({ at: "tell" });
            say("og.err.draft_expired");
          }}
          onDone={(left) => void finish(left)}
        />
      ) : (
        <div data-part="onego-done" className="flex min-w-0 flex-col gap-4">
          <div>
            <h2 ref={heading} tabIndex={-1} className="m-0 font-display text-2xl font-semibold leading-tight text-ink outline-none">
              {t("og.done.title")}
            </h2>
            <p className="m-0 mt-1 text-base text-muted">{saved.length > 0 ? t("og.done.saved", { n: saved.length }) : t(screen.same ? "og.done.same" : "og.done.none")}</p>
            {screen.left.length > 0 ? <p className={`${errorLine} m-0 mt-2`}>{t("og.done.left", { what: screen.left.join(", ") })}</p> : null}
          </div>
          {skipped > 0 ? (
            <p data-part="onego-skipped" className={`${warnBox} m-0`}>
              {/* no number: one thing can be skipped twice (as an item and as a price range) */}
              {t("og.done.skipped")}
              {owner ? (
                <>
                  {" "}
                  <Link href={`${base}/what-you-sell`} prefetch={false} className="font-semibold underline">
                    {t("og.done.skipped.fix")}
                  </Link>
                </>
              ) : null}
            </p>
          ) : null}
          {knows ? <KnowsList knows={knows} words={words} lang={lang} base={base} hasCatalogue={hasCatalogue} /> : <p className="m-0 text-base text-muted">{t(checking ? "og.done.loading" : "og.done.unread")}</p>}
          <button type="button" onClick={onDone} className={btnMain}>
            {t("og.done.finish")}
          </button>
        </div>
      )}
    </section>
  );
}
