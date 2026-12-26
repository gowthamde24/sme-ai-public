"use client";

import { PLACEHOLDERS, SAMPLE_CUSTOMER, SAMPLE_ROLE, fillOpening, unknownPlaceholders } from "@/lib/opening-line/types";
import { LAUNCH_LANGS, withKept } from "@/lib/languages";
import * as React from "react";

import { type CallLang } from "@/lib/assistant/types";
import type { PracticeTurn } from "@/lib/api/talk-training";
import { introduceProblem } from "@/lib/talk-training/introduce";
import { sampleUrl } from "@/lib/voice-samples/types";
import { ADDRESSES, LIMITS, sayLikeLine, type Pair, type SayLike, type TalkError, type TalkTraining as Doc, type TalkTrainingState } from "@/lib/talk-training/types";

import { HowAssistantSpeaks, type SpeaksPanel } from "./HowAssistantSpeaks";
import { IntroduceAsField } from "./IntroduceAsField";
import { AddBySpeaking } from "../voice-input/LazyAddBySpeaking";
import { DictInput, DictTextarea } from "../voice-input/Dictatable";
import { VoicePractice } from "./VoicePractice";
import { alertBox, btnMain, btnQuiet, checkRow, fieldHelp, fieldInput, fieldLabel, fieldTextarea, okBox, surface } from "../ui";
import { makeT, type Words } from "../words";
import { ExampleLine } from "../ExampleLine";
import { EXAMPLE_PH, type Examples } from "@/lib/examples/types";

type Out = { ok: true; data: TalkTrainingState } | { ok: false; error: TalkError };
export type TalkTrainingActions = { save: (input: unknown) => Promise<Out>; reset: () => Promise<Out> };
export type PracticeError = "forbidden" | "invalid" | "unavailable" | "busy" | "not_available" | "employee_off" | "employee_gone" | "down";
/** A practice call's next answer (app v4): the language, the turns so far (the last the customer's) and the unsaved training (null = the saved one). */
export type PracticeFn = (language: CallLang, turns: PracticeTurn[], training: Doc | null, /** the AI employee that answers; nothing = the main assistant */ employeeId?: string | null) => Promise<{ ok: true; data: { reply: string; ended: boolean; handover: boolean; employeeId?: string } } | { ok: false; error: PracticeError }>;
const chip = (on: boolean) => `min-h-11 rounded-md border px-4 text-sm font-semibold ${on ? "border-ink bg-ink text-bg" : "border-edge bg-surface text-muted hover:bg-surface-2"}`;
const h3 = "text-base font-semibold text-ink";
/** app v4: the greeting is written in these, in this order; Tamil, Malayalam and Marathi are hidden while they are paused (owner, 9 Nov 2026). */
const PRACTICE_TURNS = 20; // the contract's limit on turns sent at once

/**
 * Settings > AI assistant > "How I talk to customers" (calls-like-a-pro part 3, C1's docs/contracts/talk-training.md). The Owner teaches the assistant: the greeting per language, how to address people (never "sir / madam" unless chosen), the
 * questions to ask one at a time, the words it must never say (checked by code before every line it speaks), answers to objections and a few good examples. The platform's own rules are listed read-only. One Save sends the whole document;
 * "Use the suggested ones" goes back to the defaults. Both need the Owner's second factor (the screen says so). An Admin reads it. What is shown after a save is what the API answered.
 */
export function TalkTraining({ words, initial, langNames, canEdit, securityHref, actions, business = null, v4 = false, practice = null, voice = null, speaks = null, offered = LAUNCH_LANGS, assistantName = null, addressToo = false, hearIt = null, examples = {}, greetingExamples = {} }: { /** the greyed examples of this business type (never_promise, faq_question, faq_answer) in the app's language, resolved by the page: placeholders and lines under long boxes only, never saved */ examples?: Examples; /** the greeting's example per call language (the line under the greeting box) */ greetingExamples?: Partial<Record<string, string>>; /** My assistant (design system v6): "Hear it" and "Edit" beside the greeting. `endpoint` is this workspace's voice-sample route; null = not there. */ hearIt?: { endpoint: string } | null; /** My assistant (design system v6): the Addresses choice (garu, sir or madam, by name, ji) stays beside "How your assistant speaks" instead of being replaced by its tone. */ addressToo?: boolean; /** The assistant's name, for the made-up preview of the greeting. */ assistantName?: string | null; /** The languages to offer (lib/languages.ts, ONE list for every picker); one that already has a greeting stays. */ offered?: readonly CallLang[]; /** "How your assistant speaks" (SPEAKS_PANEL_SCREENS, owner 11 Nov; C1's contract docs/contracts/how-assistant-speaks.md): one panel (Tone, Words, Region, Introduce as) in place of "How to address customers"; null = not there. */ speaks?: SpeaksPanel | null; words?: Words; initial: TalkTrainingState; langNames: Record<CallLang, string>; canEdit: boolean; securityHref: string; actions: TalkTrainingActions; /** The business's name, for the suggested greeting's hint only ({business} stays in what is saved). */ business?: string | null; /** app v4 (APP_V4): "Say it like this", what goes into the instructions, and practice calls. (The say-like list is kept in every save either way.) */ v4?: boolean; practice?: PracticeFn | null; /** app v4: practice by voice (C1 #402): the Live talk socket's address and the route that gives its sign-in; null = not offered */ voice?: { url: string; tokenUrl: string; employees?: readonly import("@/lib/employees/practice-types").PracticeEmployee[] } | null }) {
  const t = makeT(words);
  const [state, setState] = React.useState(initial);
  const [doc, setDoc] = React.useState<Doc>(initial.training);
  const [lang, setLang] = React.useState<CallLang>(offered.find((l) => initial.training.greeting[l] !== undefined) ?? "te");
  const [dirty, setDirty] = React.useState(false);
  const [confirmReset, setConfirmReset] = React.useState(false);
  const [busy, start] = React.useTransition();
  const [hearing, setHearing] = React.useState(false);
  const audio = React.useRef<HTMLAudioElement | null>(null);
  React.useEffect(() => () => audio.current?.pause(), []);
  const hear = () => {
    if (!hearIt) return;
    audio.current?.pause();
    if (hearing) return setHearing(false);
    const a = new Audio(sampleUrl(hearIt.endpoint, { voice: "female_warm", lang, tone: "warm", name: "" }));
    audio.current = a;
    a.onended = () => setHearing(false);
    a.onerror = () => setHearing(false);
    setHearing(true);
    a.play().catch(() => setHearing(false));
  };
  const [message, setMessage] = React.useState<{ ok: true; key: "tt.saved" | "tt.reset.done" } | { ok: false; error: TalkError } | null>(null);

  const change = (next: Partial<Doc>) => {
    setDoc((d) => ({ ...d, ...next }));
    setDirty(true);
    setMessage(null);
  };
  const answered = (out: Out, key: "tt.saved" | "tt.reset.done") => {
    if (!out.ok) return setMessage({ ok: false, error: out.error });
    setState(out.data);
    setDoc(out.data.training);
    setDirty(false);
    setConfirmReset(false);
    setMessage({ ok: true, key });
  };
  const save = () => start(async () => answered(await actions.save(doc), "tt.saved"));
  const reset = () => start(async () => answered(await actions.reset(), "tt.reset.done"));
  const off = !canEdit || busy;
  // the four placeholders the call fills in ({customer} {assistant} {business} {agent_role}); anything else in braces is refused by the API (422 invalid)
  const unknownInGreeting = unknownPlaceholders(doc.greeting[lang] ?? "");
  const anyUnknown = Object.values(doc.greeting).some((g) => g !== undefined && unknownPlaceholders(g).length > 0);

  return (
    <section className={`${surface} flex flex-col gap-5`} aria-labelledby="tt-h" data-part="talk-training">
      <div>
        <h2 id="tt-h" className="font-display text-xl font-semibold">
          {t("tt.title")}
        </h2>
        <p className={fieldHelp}>{t("tt.sub")}</p>
        {state.saved ? null : <p className={fieldHelp} data-part="tt-defaults">{t("tt.defaults")}</p>}
        {canEdit ? null : <p className={fieldHelp}>{t("tt.owneronly")}</p>}
      </div>

      <div data-part="tt-greeting">
        <p className={h3}>{t("tt.greeting")}</p>
        <div role="group" aria-label={t("tt.greeting.lang")} className="mt-2 flex flex-wrap gap-2">
          {withKept(offered, ...Object.keys(doc.greeting)).map((l) => (
            <button key={l} type="button" aria-pressed={l === lang} onClick={() => setLang(l)} className={chip(l === lang)}>
              {langNames[l]}
              {doc.greeting[l] !== undefined ? <span aria-hidden="true"> ·</span> : null}
            </button>
          ))}
        </div>
        <label htmlFor="tt-greeting" className="sr-only">
          {t("tt.greeting")}
        </label>
        {/* the hint is the standard inbound greeting the API suggests (C1 #364), with the name of the business for reading; what is saved keeps {business} */}
        <DictTextarea
          voice="allow"
          wrap="mt-3"
          id="tt-greeting"
          lang={lang}
          rows={2}
          maxLength={LIMITS.greeting.max}
          value={doc.greeting[lang] ?? ""}
          placeholder={(state.defaults.greeting[lang] ?? "").replaceAll("{business}", business ?? "{business}")}
          disabled={off}
          onChange={(e) => {
            const greeting = { ...doc.greeting };
            if (e.target.value === "") delete greeting[lang];
            else greeting[lang] = e.target.value;
            change({ greeting });
          }}
          className={fieldTextarea}
        />
        {canEdit ? <ExampleLine text={greetingExamples[lang]?.replaceAll("{business}", business ?? "{business}")} /> : null}
        <p className={fieldHelp}>{t("tt.greeting.help")}</p>
        {hearIt ? (
          <div className="mt-2 flex flex-wrap gap-2" data-part="tt-greeting-hear">
            <button type="button" aria-pressed={hearing} onClick={hear} className={btnQuiet}>
              {t(hearing ? "mya.v.stop" : "mya.v.greet.hear")}
            </button>
            {canEdit ? (
              <button type="button" onClick={() => document.getElementById("tt-greeting")?.focus()} className={btnQuiet}>
                {t("mya.v.greet.edit")}
              </button>
            ) : null}
          </div>
        ) : null}
        {canEdit ? (
          <div className="mt-2 flex flex-wrap items-center gap-2" data-part="tt-greeting-insert">
            <span className="text-sm text-muted">{t("ope.insert")}</span>
            {PLACEHOLDERS.map((p) => (
              <button key={p} type="button" disabled={off} onClick={() => change({ greeting: { ...doc.greeting, [lang]: `${doc.greeting[lang] ?? ""}{${p}}`.slice(0, LIMITS.greeting.max) } })} className="min-h-11 rounded-md border border-edge bg-surface px-3 text-sm hover:bg-surface-2">
                {`{${p}}`}
              </button>
            ))}
          </div>
        ) : null}
        {unknownInGreeting.length > 0 ? (
          <p role="alert" className="mt-1.5 text-sm font-medium text-red-text" data-part="tt-greeting-unknown">
            {t("ope.err.unknown", { names: unknownInGreeting.map((n) => `{${n}}`).join(", ") })}
          </p>
        ) : null}
        {(doc.greeting[lang] ?? "").trim() !== "" ? (
          <div className="mt-3 rounded-xl bg-surface-2 p-4" data-part="tt-greeting-preview">
            <p className="text-sm font-semibold text-muted">{t("ope.preview")}</p>
            <p lang={lang} className="mt-1 text-lg" aria-live="polite">
              {fillOpening(doc.greeting[lang] ?? "", { customer: SAMPLE_CUSTOMER[lang], assistant: assistantName ?? "…", business: business ?? "…", agent_role: SAMPLE_ROLE[lang] })}
            </p>
          </div>
        ) : null}
      </div>

      {speaks && !addressToo ? null : (
      <fieldset data-part="tt-address">
        <legend className={h3}>{t("tt.address")}</legend>
        <div className="mt-1 flex flex-col">
          {ADDRESSES.map((a) => (
            <label key={a} className={checkRow}>
              <input type="radio" name="tt-address" value={a} checked={doc.address === a} disabled={off} onChange={() => change({ address: a })} className="size-5 shrink-0 accent-brand-text" />
              {t(`tt.address.${a}` as "tt.address.plain")}
            </label>
          ))}
        </div>
      </fieldset>
      )}

      {speaks ? (
        <HowAssistantSpeaks t={t} langNames={langNames} business={business} off={off} panel={speaks} securityHref={securityHref} />
      ) : doc.introduceAs !== null ? (
        <IntroduceAsField t={t} value={doc.introduceAs} off={off} business={business} onChange={(introduceAs) => change({ introduceAs })} />
      ) : null}

      {/* the page's order (owner, 9 Nov 2026): the greeting and tone, then what never to say and how to say it, then the rest, then practice */}
      <List id="never" example={examples.never_promise} t={t} items={doc.neverSay} max={LIMITS.neverSay.count} length={LIMITS.neverSay.max} off={off} onChange={(neverSay) => change({ neverSay })} />
      {v4 && doc.sayLike !== null ? <SayLikes t={t} items={doc.sayLike} off={off} onChange={(sayLike) => change({ sayLike })} /> : null}
      <List id="questions" example={examples.ask_customer} /* what the ASSISTANT asks the customer */ t={t} items={doc.questions} max={LIMITS.question.count} length={LIMITS.question.max} off={off} onChange={(questions) => change({ questions })} numbered />
      <Pairs id="objections" t={t} items={doc.objections} max={LIMITS.objection.count} length={LIMITS.objection.max} off={off} onChange={(objections) => change({ objections })} onSavePair={(a, b) => start(async () => answered(await actions.save({ ...doc, objections: [...doc.objections, { a, b }] }), "tt.saved"))} />
      <Pairs id="examples" examples={{ a: examples.faq_question, b: examples.faq_answer }} t={t} items={doc.examples} max={LIMITS.example.count} length={LIMITS.example.max} off={off} onChange={(examples) => change({ examples })} onSavePair={(a, b) => start(async () => answered(await actions.save({ ...doc, examples: [...doc.examples, { a, b }] }), "tt.saved"))} />

      {v4 ? <Instructions t={t} doc={doc} /> : null}

      {state.rules.length > 0 ? (
        <div className="rounded-xl bg-surface-2 p-4" data-part="tt-rules">
          <p className={h3}>{t("tt.rules")}</p>
          <ul className="mt-1 list-disc pl-5 text-sm text-muted">
            {state.rules.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {canEdit ? (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={save} disabled={busy || !dirty || anyUnknown || (doc.introduceAs !== null && introduceProblem(doc.introduceAs) !== null)} className={btnMain}>
            {busy ? t("tt.saving") : t("tt.save")}
          </button>
          {confirmReset ? (
            <>
              <span className="text-sm text-muted">{t("tt.reset.sure")}</span>
              <button type="button" onClick={reset} disabled={busy} className={btnQuiet}>
                {t("tt.reset.yes")}
              </button>
              <button type="button" onClick={() => setConfirmReset(false)} disabled={busy} className={btnQuiet}>
                {t("tt.reset.no")}
              </button>
            </>
          ) : state.saved ? (
            <button type="button" onClick={() => setConfirmReset(true)} disabled={busy} className={btnQuiet}>
              {t("tt.reset")}
            </button>
          ) : null}
        </div>
      ) : null}
      {message?.ok ? (
        <p role="status" className={okBox}>
          {t(message.key)}
        </p>
      ) : null}
      {message && !message.ok ? (
        <p role="alert" className={alertBox}>
          {t(`tt.err.${message.error}` as "tt.err.down")}
          {message.error === "mfa" ? (
            <>
              {" "}
              <a href={securityHref} className="font-semibold underline">
                {t("today.err.mfa.link")}
              </a>
            </>
          ) : null}
        </p>
      ) : null}
      {v4 && practice ? <Practice offered={offered} t={t} doc={dirty ? doc : null} langNames={langNames} first={lang} practice={practice} voice={voice} unsaved={dirty} words={words} /> : null}
    </section>
  );
}

/** "Say it like this" (app v4): the business's own word, and optionally the word it replaces. */
export function SayLikes({ t, items, off, onChange }: { t: T; items: SayLike[]; off: boolean; onChange: (next: SayLike[]) => void }) {
  const set = (i: number, next: Partial<SayLike>) => onChange(items.map((p, j) => (j === i ? { ...p, ...next } : p)));
  return (
    <div data-part="tt-say">
      <p className={h3}>{t("tt.say")}</p>
      <p className={fieldHelp}>{t("tt.say.help", { n: LIMITS.sayLike.count })}</p>
      <ul className="mt-2 flex flex-col gap-2">
        {items.map((p, i) => (
          <li key={i} className="grid items-end gap-2 sm:grid-cols-[1fr_1fr_auto]">
            <div className="block">
              <span id={`tt-say-say-${i}`} className={fieldLabel}>
                {t("tt.say.say")}
              </span>
              <DictInput voice="allow" aria-labelledby={`tt-say-say-${i}`} value={p.say} maxLength={LIMITS.sayLike.max} disabled={off} onChange={(e) => set(i, { say: e.target.value })} className={fieldInput} />
            </div>
            <div className="block">
              <span id={`tt-say-instead-${i}`} className={fieldLabel}>
                {t("tt.say.instead")}
              </span>
              <DictInput voice="allow" aria-labelledby={`tt-say-instead-${i}`} value={p.insteadOf ?? ""} maxLength={LIMITS.sayLike.max} disabled={off} onChange={(e) => set(i, { insteadOf: e.target.value === "" ? null : e.target.value })} className={fieldInput} />
            </div>
            {off ? null : (
              <button type="button" onClick={() => onChange(items.filter((_, j) => j !== i))} className={`${btnQuiet} justify-self-start`} aria-label={t("tt.remove.n", { n: i + 1 })}>
                {t("tt.remove")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {off || items.length >= LIMITS.sayLike.count ? null : (
        <button type="button" onClick={() => onChange([...items, { say: "", insteadOf: null }])} className={`${btnQuiet} mt-2`}>
          {t("tt.say.add")}
        </button>
      )}
    </div>
  );
}

/** What goes into every call's instructions about words (the contract: one line per item), read-only, from what is on the page. */
export function Instructions({ t, doc }: { t: T; doc: Doc }) {
  const never = doc.neverSay.map((x) => x.trim()).filter((x) => x.length >= 2);
  const say = (doc.sayLike ?? []).filter((p) => p.say.trim().length >= 2).map((p) => sayLikeLine({ say: p.say.trim(), insteadOf: p.insteadOf?.trim() || null }));
  const block = (title: string, lines: string[]) => (
    <div>
      <p className="m-0 text-sm font-bold text-muted">{title}</p>
      {lines.length ? (
        <ul className="m-0 mt-1 list-none p-0 text-sm text-ink">
          {lines.map((l) => (
            <li key={l} className="[overflow-wrap:anywhere]">
              {l}
            </li>
          ))}
        </ul>
      ) : (
        <p className="m-0 mt-1 text-sm text-muted">{t("tt.preview.none")}</p>
      )}
    </div>
  );
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-dashed border-edge p-4" data-part="tt-preview">
      <div>
        <p className={h3}>{t("tt.preview")}</p>
        <p className={fieldHelp}>{t("tt.preview.help")}</p>
      </div>
      {block(t("tt.preview.never"), never.map((x) => `"${x}"`))}
      {doc.sayLike === null ? null : block(t("tt.preview.say"), say)}
    </div>
  );
}

/** A practice call in text (app v4): the Owner types as the customer; the assistant answers with the same prompt and rules as a real call (C1's practice endpoint). Nothing is sent or kept. */
function Practice({ offered, t, doc, langNames, first, practice, voice, unsaved, words }: { offered: readonly CallLang[]; t: T; doc: Doc | null; langNames: Record<CallLang, string>; first: CallLang; practice: PracticeFn; voice: { url: string; tokenUrl: string; employees?: readonly import("@/lib/employees/practice-types").PracticeEmployee[] } | null; unsaved: boolean; words?: Words }) {
  const [lang, setLang] = React.useState<CallLang>(first);
  const [turns, setTurns] = React.useState<PracticeTurn[]>([]);
  const [text, setText] = React.useState("");
  const [end, setEnd] = React.useState<"ended" | "handover" | null>(null);
  const [error, setError] = React.useState<PracticeError | null>(null);
  const [busy, start] = React.useTransition();
  const full = turns.length + 1 > PRACTICE_TURNS;
  const send = () => {
    const line = text.trim();
    if (!line || busy || end || full) return;
    const next: PracticeTurn[] = [...turns, { who: "customer", text: line.slice(0, 400) }];
    setTurns(next);
    setText("");
    setError(null);
    start(async () => {
      const out = await practice(lang, next, doc);
      if (!out.ok) {
        setError(out.error);
        setTurns(turns); // the line was not answered: it goes back into the box
        setText(line);
        return;
      }
      setTurns([...next, { who: "assistant", text: out.data.reply }]);
      if (out.data.ended) setEnd("ended");
      else if (out.data.handover) setEnd("handover");
    });
  };
  const again = () => {
    setTurns([]);
    setEnd(null);
    setError(null);
  };
  return (
    <div className="flex flex-col gap-3 border-t border-line pt-5" data-part="tt-practice" data-orb-avoid="">
      <div>
        <h3 className={`${h3} font-display text-lg`}>{t("tt.practice")}</h3>
        <p className={fieldHelp}>{t("tt.practice.help")}</p>
      </div>
      <div role="group" aria-label={t("tt.practice.lang")} className="flex flex-wrap gap-2">
        {withKept(offered, lang).map((l) => (
          <button key={l} type="button" aria-pressed={l === lang} disabled={turns.length > 0} onClick={() => setLang(l)} className={chip(l === lang)}>
            {langNames[l]}
          </button>
        ))}
      </div>
      {turns.length ? (
        <ol className="m-0 flex list-none flex-col gap-2 p-0" aria-live="polite" data-part="tt-practice-turns">
          {turns.map((x, i) => (
            <li key={i} className={`max-w-[85%] rounded-xl px-3 py-2 text-sm ${x.who === "customer" ? "self-end bg-surface-2 text-ink" : "self-start border border-line bg-brand-bg text-ink"}`} data-who={x.who}>
              <span className="block text-xs font-bold text-muted">{x.who === "customer" ? t("tt.practice.you") : t("tt.practice.ai")}</span>
              <span lang={lang} className="[overflow-wrap:anywhere]">
                {x.text}
              </span>
            </li>
          ))}
        </ol>
      ) : null}
      {end ? <p className="m-0 text-sm font-semibold text-muted">{t(end === "ended" ? "tt.practice.ended" : "tt.practice.handover")}</p> : null}
      {full && !end ? <p className="m-0 text-sm text-muted">{t("tt.practice.full")}</p> : null}
      {error ? (
        <p role="alert" className={alertBox}>
          {t(`tt.practice.err.${error}` as "tt.practice.err.down")}
        </p>
      ) : null}
      {end || full ? null : (
        <form
          className="flex flex-col"
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
        >
          <span id="tt-practice-in" className={fieldLabel}>
            {t("tt.practice.input")}
          </span>
          {/* the box and the button are ONE row of the same height (the label sits above both) */}
          <div className="flex items-stretch gap-2" data-part="practice-row">
            <div className="block min-w-0 flex-1 [&>div]:h-full [&_input]:h-full [&_input]:min-h-14">
              <DictInput voice="allow" aria-labelledby="tt-practice-in" lang={lang} value={text} maxLength={400} disabled={busy} onChange={(e) => setText(e.target.value)} className={fieldInput} />
            </div>
            <button type="submit" disabled={busy || text.trim() === ""} className={`${btnMain} shrink-0 disabled:!border-edge disabled:!bg-surface-2 disabled:!text-muted disabled:!opacity-100`}>
              {busy ? t("tt.practice.sending") : t("tt.practice.send")}
            </button>
          </div>
        </form>
      )}
      {turns.length ? (
        <button type="button" onClick={again} disabled={busy} className={`${btnQuiet} self-start`}>
          {t("tt.practice.again")}
        </button>
      ) : null}
      {voice ? <VoicePractice w={words ?? {}} url={voice.url} tokenUrl={voice.tokenUrl} language={lang} unsaved={unsaved} employees={voice.employees} /> : null}
    </div>
  );
}

export type T = ReturnType<typeof makeT>;

/** A short list of lines (the questions, in order; the words never to say): a box per line, Remove, and Add while there is room. */
export function List({ id, t, items, max, length, off, onChange, numbered = false, example }: { /** the greyed example of each box (a placeholder only) */ example?: string; id: "questions" | "never"; t: T; items: string[]; max: number; length: number; off: boolean; onChange: (next: string[]) => void; numbered?: boolean }) {
  const Tag = numbered ? "ol" : "ul";
  return (
    <div data-part={`tt-${id}`}>
      <p className={h3} id={`tt-${id}-h`}>
        {t(`tt.${id}` as "tt.questions")}
      </p>
      <p className={fieldHelp}>{t(`tt.${id}.help` as "tt.questions.help", { n: max })}</p>
      <Tag className="mt-2 flex flex-col gap-2" aria-labelledby={`tt-${id}-h`}>
        {items.map((v, i) => (
          <li key={i} className="flex items-start gap-2">
            {numbered ? <span className="w-5 shrink-0 pt-3 text-right text-sm text-muted">{i + 1}.</span> : null}
            <DictInput voice="allow" wrap="min-w-0 flex-1" aria-label={t(`tt.${id}.one` as "tt.questions.one", { n: i + 1 })} value={v} placeholder={example} maxLength={length} disabled={off} onChange={(e) => onChange(items.map((x, j) => (j === i ? e.target.value : x)))} className={`${fieldInput} ${EXAMPLE_PH}`} />
            {off ? null : (
              <button type="button" onClick={() => onChange(items.filter((_, j) => j !== i))} className={btnQuiet} aria-label={t("tt.remove.n", { n: i + 1 })}>
                {t("tt.remove")}
              </button>
            )}
          </li>
        ))}
      </Tag>
      {off || items.length >= max ? null : (
        <button type="button" onClick={() => onChange([...items, ""])} className={`${btnQuiet} mt-2`}>
          {t(`tt.${id}.add` as "tt.questions.add")}
        </button>
      )}
    </div>
  );
}

/** Pairs of lines: what the customer says and the answer (objections), or the customer's line and the Owner's good answer (examples). */
export function Pairs({ id, t, items, max, length, off, onChange, onSavePair, examples = {} }: { /** the greyed examples of the two boxes (placeholders; the answer box also shows its example as a line under it) */ examples?: { a?: string; b?: string }; id: "objections" | "examples"; t: T; items: Pair[]; max: number; length: number; off: boolean; onChange: (next: Pair[]) => void; /** "Add by speaking" → Save: the pair is added and the training saved (a press of Save in that flow) */ onSavePair: (a: string, b: string) => void }) {
  const set = (i: number, key: "a" | "b", v: string) => onChange(items.map((p, j) => (j === i ? { ...p, [key]: v } : p)));
  return (
    <div data-part={`tt-${id}`}>
      <p className={h3}>{t(`tt.${id}` as "tt.objections")}</p>
      <p className={fieldHelp}>{t(`tt.${id}.help` as "tt.objections.help", { n: max })}</p>
      <ul className="mt-2 flex flex-col gap-3">
        {items.map((p, i) => (
          <li key={i} className="grid gap-2 rounded-xl border border-line p-3 sm:grid-cols-2">
            <div className="block">
              <span id={`tt-${id}-a-${i}`} className={fieldLabel}>
                {t(`tt.${id}.a` as "tt.objections.a")}
              </span>
              <DictInput voice="allow" aria-labelledby={`tt-${id}-a-${i}`} value={p.a} placeholder={examples.a} maxLength={length} disabled={off} onChange={(e) => set(i, "a", e.target.value)} className={`${fieldInput} ${EXAMPLE_PH}`} />
            </div>
            <div className="block">
              <span id={`tt-${id}-b-${i}`} className={fieldLabel}>
                {t(`tt.${id}.b` as "tt.objections.b")}
              </span>
              <DictTextarea voice="allow" aria-labelledby={`tt-${id}-b-${i}`} rows={2} value={p.b} placeholder={examples.b} maxLength={length} disabled={off} onChange={(e) => set(i, "b", e.target.value)} className={`${fieldTextarea} ${EXAMPLE_PH}`} />
              {off ? null : <ExampleLine text={examples.b} />}
            </div>
            {off ? null : (
              <button type="button" onClick={() => onChange(items.filter((_, j) => j !== i))} className={`${btnQuiet} justify-self-start`} aria-label={t("tt.remove.n", { n: i + 1 })}>
                {t("tt.remove")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {off || items.length >= max ? null : (
        <button type="button" onClick={() => onChange([...items, { a: "", b: "" }])} className={`${btnQuiet} mt-2`}>
          {t(`tt.${id}.add` as "tt.objections.add")}
        </button>
      )}
      {!off && items.length < max ? <AddBySpeaking onSave={(a, b) => onSavePair(a, b)} maxQ={length} maxA={length} /> : null}
    </div>
  );
}
