"use client";

import Link from "next/link";
import * as React from "react";

import { primeAudio } from "@/lib/browser-voice/audio-io";
import { isVoiceLang } from "@/lib/browser-voice/protocol";
import type { AnsweredLines, MoreLines, PausedBy, Teammate } from "@/lib/employees/copy";
import type { Employee } from "@/lib/employees/types";

import { TalkLiveBody } from "../../ds/talk/TalkLive";
import { useTalkLive } from "../../ds/talk/use-talk-live";
import { PracticeOutcome } from "../../practice/PracticeOutcome";
import { AskVoiceContext } from "../../today/ask/ask-store";
import { alertBox, btnMain, btnQuiet, surface } from "../../ui";
import { makeT, type Words } from "../../words";
import type { AnswersKept } from "./JobQuestions";
import { NumbersList, type LineActions } from "./NumbersList";
import { PausedNote } from "./WhoCard";

const h2 = "m-0 text-lg font-bold leading-snug text-ink";

/** After Create: talk to it first, then choose the number it answers (one of the shop's, another one, or later). It has no number yet, so nobody else can call it. */
export function ReadyScreen({ employee, mainName, language, lines, team, words, base, actions, paused, more, answers }: { answers?: AnswersKept | null; paused?: PausedBy; more?: MoreLines; employee: Employee; mainName: string; language: string; lines: AnsweredLines | null; team: readonly Teammate[]; words: Words; base: string; actions: LineActions }) {
  const t = makeT(words);
  const { name } = employee;
  const voice = React.useContext(AskVoiceContext);
  const [reached, setReached] = React.useState(false); // a number of the shop is answered by it now
  const head = React.useRef<HTMLHeadingElement>(null);
  React.useEffect(() => {
    head.current?.focus(); // the form is gone: a screen reader and the phone's screen start here
    head.current?.scrollIntoView?.({ block: "center" });
  }, []);
  return (
    <div data-part="copy-ready" className="flex max-w-2xl flex-col gap-4">
      <div>
        <h2 ref={head} tabIndex={-1} className="m-0 text-2xl font-bold leading-tight text-ink outline-none">
          {t("emp.copy.ready", { name })}
        </h2>
        {reached ? null : <p className="m-0 mt-1 text-[15px] text-muted">{t("emp.copy.ready.d")}</p>}
      </div>
      {answers ? (
        <p role={answers === "lost" ? "alert" : undefined} data-part="copy-answers" className={answers === "lost" ? `${alertBox} m-0` : "m-0 text-[15px] text-ink"}>
          {t(`emp.q.${answers}`)}
        </p>
      ) : null}
      <PausedNote by={paused} words={words} base={base} />
      <section className={`${surface} flex flex-col gap-3`} data-part="copy-try">
        <h2 className={h2}>{t("emp.copy.try.h")}</h2>
        {/* no voice here: say so. The made-up conversation of other screens is never played for a real employee */}
        {voice ? <Talk employee={employee} language={language} words={words} /> : <p className="m-0 text-base text-ink">{t("emp.calls.try.no_voice")}</p>}
        <Link href={`${base}/employees/${employee.id}?tab=own`} prefetch={false} className="inline-flex min-h-11 w-fit items-center font-semibold text-brand-text underline underline-offset-2">
          {t("emp.copy.change", { name })}
        </Link>
      </section>
      <section className={`${surface} flex flex-col gap-3`} data-part="copy-number">
        <h2 className={h2}>{t("emp.copy.num.h", { name })}</h2>
        {lines === null ? (
          <p className="m-0 text-base text-ink">{t("emp.copy.num.unread")}</p>
        ) : lines.lines.length === 0 ? (
          <p className="m-0 text-base text-ink">{t("emp.copy.num.none")}</p>
        ) : (
          <NumbersList first={lines} team={team} mainName={mainName} words={words} canEdit actions={actions} paused={!!paused} more={more} only={{ id: employee.id, name }} onLines={(now) => setReached(now.lines.some((l) => l.employeeId === employee.id && l.answering))} />
        )}
        <div className="flex flex-wrap gap-2">
          <Link href={`${base}/phone-number`} prefetch={false} className={btnQuiet}>
            {t("emp.copy.num.another")}
          </Link>
          <Link href={`${base}/jobs`} prefetch={false} className={btnQuiet}>
            {t("emp.copy.num.later")}
          </Link>
        </div>
      </section>
    </div>
  );
}

function Talk({ employee, language, words }: { employee: Employee; language: string; words: Words }) {
  const t = makeT(words);
  const live = useTalkLive("practice", { ...(isVoiceLang(language) ? { language } : {}), practice: { employeeId: employee.id } });
  const { finished, end } = live;
  React.useEffect(() => {
    if (finished) end();
  }, [finished, end]);
  if (live.active) return <TalkLiveBody live={live} words={words} language={employee.name} />;
  return (
    <>
      <p className="m-0 text-[15px] text-muted">{t("emp.copy.try.d")}</p>
      <PracticeOutcome outcome={live.outcome} followUp={live.followUp} words={(k) => t(k)} prefix="tv6.talk.outcome" />
      <button
        type="button"
        data-part="copy-talk"
        onClick={() => {
          primeAudio(); // the microphone is asked for IN this tap
          live.start();
        }}
        className={`${btnMain} self-start max-sm:w-full`}
      >
        {t("emp.copy.try")}
      </button>
    </>
  );
}
