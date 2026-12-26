"use client";

import { isVoiceLang } from "@/lib/browser-voice/protocol";
import Link from "next/link";
import * as React from "react";

import { Orb } from "@/components/v2/Orb";
import type { PracticeTurn } from "@/lib/api/talk-training";
import { firstEmployee, sentEmployee, type PracticeEmployee } from "@/lib/employees/practice-types";
import { CALL_LANGS, type CallLang } from "@/lib/assistant/types";
import { primeAudio } from "@/lib/browser-voice/audio-io";

import type { PracticeError, PracticeFn } from "../assistant/TalkTraining";
import { PracticeOutcome } from "../practice/PracticeOutcome";
import { PracticeSetup } from "../practice/PracticeSetup";
import { TalkLiveBody } from "../ds/talk/TalkLive";
import { useTalkLive } from "../ds/talk/use-talk-live";
import { TeachThis, type TeachActions } from "../ds/TeachThis";
import { alertBox, btnMain, btnQuiet, fieldHelp, fieldLabel, fieldTextarea } from "../ui";
import { makeT, type Words } from "../words";

const TURNS = 20; // the contract's limit on the turns of a practice call
const unique = () => `practice-${Date.now().toString(36)}`;

/**
 * The Practice panel, on the RIGHT of every tab of My assistant (below the tab on a phone) (owner, 13 Nov 2026): the real orb; "Talk now" (the voice conversation IN PLACE, no popup; the voice is mocked on staging); "Call my phone" (the sandbox test call: it opens the Calls page's own test-call
 * form, which rings only a phone on the deployment's test list, never a customer's number); and the assistant's answers, each with "Teach this" (source "practice"; only the Owner and Admin get `teach`). Typing as a customer uses C1's practice endpoint, the same one as Talk training.
 * Nothing is called or sent from here. `practice` null = typing is not there; `testCallHref` null = no "Call my phone" at all (TEST_CALL_BUTTONS is off).
 */
export function PracticePanel({ words, language, langName, practice, teach, testCallHref, voiceLanguage = null, employees = [], typedToo = false }: { /** the chosen employee answers what is typed too (EMPLOYEE_COPY); false = typing is always answered by the main assistant */ typedToo?: boolean; /** the AI employees a spoken practice can be held with */ employees?: readonly PracticeEmployee[]; words?: Words; language: CallLang; langName: string; practice: PracticeFn | null; teach: TeachActions | null; testCallHref: string | null; /** The business's own language (its profile, the first one that is not English): the live conversation starts in it, with the recogniser pinned to it, and its voice speaks. Null: the app's language, detecting. */ voiceLanguage?: string | null }) {
  const t = makeT(words);
  const spoken = isVoiceLang(voiceLanguage) ? voiceLanguage : null;
  const [chosen, setChosen] = React.useState<string | null>(() => firstEmployee(employees));
  const live = useTalkLive("practice", { ...(spoken ? { language: spoken } : {}), practice: { employeeId: sentEmployee(employees, chosen) } });
  // the typed practice is a customer writing in the business's language too (not the app's), when the assistant has a voice for it
  const practiceLang: CallLang = spoken !== null && (CALL_LANGS as readonly string[]).includes(spoken) ? (spoken as CallLang) : language;
  const [talkId, setTalkId] = React.useState("practice");
  const [typedId, setTypedId] = React.useState("practice");
  // `by`: who gave the line, as the API says it (nothing = the main assistant)
  const [turns, setTurns] = React.useState<(PracticeTurn & { by?: string })[]>([]);
  const [text, setText] = React.useState("");
  const [error, setError] = React.useState<PracticeError | null>(null);
  const [ended, setEnded] = React.useState(false);
  const [busy, start] = React.useTransition();
  const input = React.useRef<HTMLTextAreaElement | null>(null);
  // the real conversation ended in a normal way (the person said bye): the panel goes back to its buttons
  const { finished, end: endTalk } = live;
  React.useEffect(() => {
    if (finished) endTalk();
  }, [finished, endTalk]);
  React.useLayoutEffect(() => {
    const el = input.current;
    if (!el) return;
    el.style.height = "auto";
    if (el.scrollHeight > 0) el.style.height = `${Math.min(el.scrollHeight + 2, 168)}px`;
  }, [text]);
  const several = typedToo && employees.length > 1;
  const nameOf = (id: string | undefined | null) => employees.find((e) => e.id === id)?.name ?? null;
  const shared = several ? t("dst.teach.shared") : null;
  const full = turns.length + 1 > TURNS;
  const talk = () => {
    primeAudio(); // the microphone is asked for IN this tap
    setTalkId(unique());
    live.start();
  };
  const send = () => {
    const line = text.trim();
    if (!practice || !line || busy || ended || full) return;
    const sid = turns.length === 0 ? unique() : typedId;
    if (turns.length === 0) setTypedId(sid);
    const next = [...turns, { who: "customer" as const, text: line.slice(0, 400) }];
    setTurns(next);
    setText("");
    setError(null);
    start(async () => {
      const out = await practice(practiceLang, next.map(({ who, text: said }) => ({ who, text: said })), null, ...(several ? [sentEmployee(employees, chosen)] : [])).catch(() => ({ ok: false as const, error: "down" as const }));
      if (!out.ok) {
        setError(out.error);
        setTurns(turns);
        setText(line);
        return;
      }
      setTurns([...next, { who: "assistant", text: out.data.reply, ...(out.data.employeeId ? { by: out.data.employeeId } : {}) }]);
      if (out.data.ended || out.data.handover) setEnded(true);
    });
  };
  const again = () => {
    setTurns([]);
    setEnded(false);
    setError(null);
  };
  // another employee is another conversation: it never answers for what the one before said
  const choose = (id: string) => {
    setChosen(id);
    if (several && id !== chosen) again();
  };
  return (
    <aside id="mya-practice" data-part="practice-panel" aria-labelledby="mya-practice-h" className="flex flex-col gap-4 rounded-xl border border-line bg-surface p-4 shadow-[var(--v2-shadow)] md:p-5">
      <div>
        <h2 id="mya-practice-h" className="font-display text-xl font-semibold">
          {t("mya.p.title")}
        </h2>
        <p className={fieldHelp}>{t("mya.p.sub")}</p>
      </div>
      {live.active ? <p className="m-0 text-sm font-semibold text-ink" data-part="practice-nothing">{t("pr.nothing")}</p> : null}
      {live.active ? (
        <TalkLiveBody
          live={live}
          words={words}
          language={langName}
          onType={() => {
            live.end();
            window.setTimeout(() => input.current?.focus(), 0);
          }}
          afterLine={(l, i) => (l.who === "assistant" ? <TeachThis words={words} source="practice" sourceId={talkId} lineIndex={i} line={l.text} actions={teach} note={shared} /> : null)}
        />
      ) : (
        <div className="flex flex-col items-center gap-3" data-part="practice-idle">
          <PracticeOutcome outcome={live.outcome} followUp={live.followUp} words={(k) => t(k)} prefix="tv6.talk.outcome" />
          {/* room for the orb's two rings, which spread about 40 px beyond it: they lay over the words above and below */}
          <div className="my-8">
            <Orb px={96} state="ambient" halo />
          </div>
          <div className="flex w-full flex-col items-center text-center">
            <PracticeSetup words={words} employees={employees} value={chosen} onChange={choose} disabled={several && busy} />
          </div>
          <div className="flex flex-wrap justify-center gap-2">
            <button type="button" onClick={talk} data-part="practice-talk" className={btnMain}>
              {t("mya.p.talk")}
            </button>
            {testCallHref ? (
              <Link href={testCallHref} data-part="practice-call" className={btnQuiet}>
                {t("mya.p.call")}
              </Link>
            ) : null}
          </div>
          {testCallHref ? <p className="m-0 text-center text-sm text-muted">{t("mya.p.call.help")}</p> : null}
        </div>
      )}
      <section aria-labelledby="mya-answers-h" data-part="practice-answers" className="flex flex-col gap-3 border-t border-line pt-4">
        <h3 id="mya-answers-h" className="font-display text-lg font-semibold">
          {t("mya.p.answers")}
        </h3>
        {turns.length === 0 ? <p className="m-0 text-sm text-muted">{t("mya.p.hint")}</p> : null}
        {several && practice && nameOf(chosen) ? (
          <p className="m-0 text-sm font-semibold text-ink" data-part="practice-who">
            {t("pr.typed.by", { name: nameOf(chosen) ?? "" })}
          </p>
        ) : null}
        {turns.length > 0 ? (
          <ol className="m-0 flex list-none flex-col gap-2 p-0" aria-live="polite" data-part="practice-turns">
            {turns.map((x, i) => (
              <li key={i} data-who={x.who} className={`max-w-[92%] rounded-xl px-3 py-2 text-sm ${x.who === "customer" ? "self-end bg-surface-2" : "self-start border border-line bg-surface-2"}`}>
                <span className="block text-xs font-bold text-muted">{x.who === "customer" ? t("tt.practice.you") : (nameOf(x.by) ?? t("tt.practice.ai"))}</span>
                <span lang={practiceLang} className="[overflow-wrap:anywhere]">
                  {x.text}
                </span>
                {x.who === "assistant" ? <TeachThis words={words} source="practice" sourceId={typedId} lineIndex={i} line={x.text} actions={teach} note={shared} /> : null}
              </li>
            ))}
          </ol>
        ) : null}
        {ended ? <p className="m-0 text-sm font-semibold text-muted">{t("tt.practice.ended")}</p> : null}
        {full && !ended ? <p className="m-0 text-sm text-muted">{t("tt.practice.full")}</p> : null}
        {error ? (
          <p role="alert" className={`${alertBox} m-0`}>
            {t(`tt.practice.err.${error}` as "tt.practice.err.down")}
          </p>
        ) : null}
        {practice && !ended && !full ? (
          <form
            className="flex flex-col"
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            <label htmlFor="mya-practice-in" className={fieldLabel}>
              {t("tt.practice.input")}
            </label>
            {/* the box and the button are ONE row of the same height (the label sits above both): the button never sits lower than the box */}
            <div className="flex items-stretch gap-2" data-part="practice-row">
              {/* grows with what is typed, up to six lines; Enter sends, Shift+Enter makes a new line */}
              <textarea id="mya-practice-in" ref={input} rows={1} lang={practiceLang} value={text} maxLength={400} disabled={busy} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => {
                if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
                e.preventDefault();
                send();
              }} className={`${fieldTextarea} block min-h-14 min-w-0 flex-1 resize-none overflow-y-auto`} />
              <button type="submit" disabled={busy || text.trim() === ""} className={`${btnMain} shrink-0 disabled:!border-edge disabled:!bg-surface-2 disabled:!text-muted disabled:!opacity-100`}>
                {busy ? t("tt.practice.sending") : t("tt.practice.send")}
              </button>
            </div>
          </form>
        ) : null}
        {turns.length > 0 ? (
          <button type="button" onClick={again} disabled={busy} className={`${btnQuiet} self-start`}>
            {t("tt.practice.again")}
          </button>
        ) : null}
      </section>
    </aside>
  );
}
