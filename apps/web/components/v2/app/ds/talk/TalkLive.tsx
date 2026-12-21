"use client";

import { SessionLanguage } from "./SessionLanguage";
import * as React from "react";

import { Orb, type OrbState } from "@/components/v2/Orb";

import { todayInIndia } from "@/components/v2/app/visits/dates";
import { formatWhen } from "@/lib/conversation/format-when";

import { PracticeOutcome } from "../../practice/PracticeOutcome";
import { btnMain, btnQuiet } from "../../ui";
import { makeT, type Words } from "../../words";
import { pieces, type TalkLine, type TalkPlan, type TalkState } from "./script";
import { BigFigures, capVars, planBlocked, PlanExtraLines, SecondStep, usePlanStep } from "./PlanBig";
import { clock, type TalkLive as Live } from "./use-talk-live";
import { NewPill, useStickyScroll } from "../sticky-scroll";
import { useExpanded } from "./use-expanded";

const stateWordOf = (live: Live, t: ReturnType<typeof makeT>): string => (live.connecting ? t("dst.connecting.label") : live.muted ? t("dst.muted.label") : t(live.state === "speaking" ? "dst.speaking" : live.state === "thinking" ? "dst.thinking" : "dst.listening"));
const ORB: Record<TalkState, OrbState> = { listening: "listen", thinking: "think", speaking: "speak" };

/** A line with its numbers, ₹ amounts and times in orange. */
function Line({ text }: { text: string }) {
  return (
    <>
      {pieces(text).map((p, i) =>
        p.key ? (
          <mark key={i} className="bg-transparent font-semibold text-brand-text">
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </>
  );
}


/** Five sound bars. With an analyser (the real conversation) they follow its loudness, written straight to the elements so a render is not needed 60 times a second; without one (a made-up conversation, or reduced motion) they move or stand as the stylesheet says. */
export function LevelBars({ analyser }: { analyser: AnalyserNode | null | undefined }) {
  const box = React.useRef<HTMLSpanElement>(null);
  React.useEffect(() => {
    const el = box.current;
    if (!el || !analyser || typeof window.matchMedia !== "function" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const bars = Array.from(el.children) as HTMLElement[];
    const data = new Uint8Array(analyser.fftSize);
    let raf = 0;
    const draw = () => {
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += ((v - 128) / 128) ** 2;
      const rms = Math.min(1, Math.sqrt(sum / data.length) * 4);
      bars.forEach((b, i) => {
        b.style.animation = "none";
        b.style.height = `${Math.round(5 + 17 * Math.min(1, rms * (0.55 + 0.45 * Math.abs(Math.sin(performance.now() / 180 + i * 1.3)))))}px`;
      });
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(raf);
      bars.forEach((b) => {
        b.style.animation = "";
        b.style.height = "";
      });
    };
  }, [analyser]);
  return (
    <span ref={box} data-part="level-bars" data-follows={analyser ? "sound" : "style"} className="ds-bars" aria-hidden="true">
      <span />
      <span />
      <span />
      <span />
      <span />
    </span>
  );
}

/** What a real plan says about itself, from the numbers the API gave (a made-up plan has none of these: its own three fields are drawn). */
function planFacts(plan: TalkPlan, t: ReturnType<typeof makeT>): string[] {
  return [
    plan.people != null ? t("bv.chat.plan.people", { n: plan.people }) : null,
    plan.messages ? t("bv.chat.plan.messages", { n: plan.messages }) : null,
    plan.minutes ? t("bv.chat.plan.minutes", { n: plan.minutes }) : null,
    plan.channel ? t(`bv.chat.plan.${plan.channel}`) : null,
    plan.cost ? plan.cost : null,
  ].filter((v): v is string => v !== null);
}
const isReal = (plan: TalkPlan) => plan.people !== undefined;

/** The first button of a plan card says what it will do (the owner's words: "సరే, కాల్ చెయ్యి" for a calling plan, "సరే, పంపు" for messages, "సరే, చెయ్యి" otherwise). */
const yesKeyOf = (plan: TalkPlan): string => (plan.channel === "call" ? "dst.yes_call" : plan.channel === "whatsapp" ? "dst.yes_send" : "dst.yes_start");

/** The time phrase of a plan (from the API's structured `when`), written in the APP's language like every label of the card (owner, 14 Nov: only what is said follows the conversation). Nothing when the API gave no time. */
function PlanWhenLine({ plan, appLang }: { plan: TalkPlan; appLang: string }) {
  const [today] = React.useState(() => todayInIndia(Date.now()));
  if (!plan.when) return null;
  return (
    <p data-part="plan-when" className="mt-1 text-sm font-semibold text-brand-text">
      {formatWhen(plan.when, appLang, today)}
    </p>
  );
}

/** What the assistant is doing while it thinks, in the app's language (the API sends only a code). */
function StepLine({ live, t }: { live: Live; t: ReturnType<typeof makeT> }) {
  if (!live.step) return null;
  return (
    <p role="status" data-part="talk-step" data-step={live.step} className="mt-2 text-sm text-muted">
      {t(`dst.step.${live.step}`)}
    </p>
  );
}

/** The sentence for a failed turn's code, in the app's language: one key per code the API sends (error-codes.md); any other code is the general "that did not work". */
const TURN_ERROR: Readonly<Record<string, string>> = {
  ai_paused_until: "dst.err.paused",
  mfa_required: "dst.err.mfa",
  action_expired: "dst.err.expired",
  action_state: "dst.err.state",
  forbidden: "dst.err.forbidden",
  not_available: "dst.err.unavailable",
  // the model could not be asked or failed (C1, 26 Nov 2026): honest sentences, not the general "that did not work"
  model_not_configured: "dst.err.model",
  assistant_failed: "dst.err.model",
  model_busy: "dst.err.busy",
  run_limit_reached: "dst.err.limit",
  agents_disabled: "dst.err.off",
  token_expiring: "dst.err.token",
  tts_unavailable: "dst.err.tts",
  daily_cap_exceeded: "dst.err.cap",
};

/** The sentences that say "Nothing was done." have a twin without it for a turn whose answer had already come. */
const withAnswer = (key: string, answered: boolean): string => (answered && (key === "dst.err.turn" || key === "dst.err.model") ? `${key}.answered` : key);

/** The line under the transcript of a real conversation: why it stopped (in plain words, with "Try again" where that helps), or the gentle notices. Never nothing. */
function Notes({ live, t }: { live: Live; t: ReturnType<typeof makeT> }) {
  const p = live.problem;
  const stopped = p
    ? p.kind === "connect"
      ? t("dst.err.connect")
      : p.kind === "lost"
        ? t("dst.err.lost")
        : p.kind === "mic"
          ? t("dst.err.mic")
          : p.word === "session"
            ? t("dst.end.session")
            : t(`bv.end.${p.word ?? "unavailable"}`)
    : null;
  return (
    <>
      {live.outcome || live.followUp ? (
        <div className="mt-2">
          <PracticeOutcome outcome={live.outcome} followUp={live.followUp} words={(k) => t(k)} prefix="tv6.talk.outcome" />
        </div>
      ) : null}
      {live.connecting ? (
        <p role="status" data-part="talk-connecting" className="mt-2 text-sm text-muted">
          {t("dst.connecting")}
        </p>
      ) : null}
      {p && stopped ? (
        <p role="alert" data-part="talk-problem" data-kind={p.kind} className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-medium text-red-text">
          <span>{stopped}</span>
          {p.retry && live.retry ? (
            <>
              {p.kind === "connect" ? <span aria-hidden="true">·</span> : null}
              <button type="button" onClick={live.retry} data-part="talk-retry" className="inline-flex min-h-11 items-center rounded-lg border border-line bg-surface px-3 font-bold text-ink hover:bg-surface-2">
                {t("dst.err.retry")}
              </button>
            </>
          ) : null}
        </p>
      ) : null}
      {live.turnProblem && !p ? (
        <p role="status" data-part="talk-turn-problem" data-code={live.turnProblem} className="mt-2 text-sm font-medium text-red-text">
          {/* "Nothing was done." is dropped when an answer for the turn already arrived (the last line is the assistant's): it would be untrue */}
          {t(withAnswer(TURN_ERROR[live.turnProblem] ?? "dst.err.turn", live.lines.at(-1)?.who === "assistant"), capVars(live.plan))}
        </p>
      ) : null}
      {live.muted && !p ? (
        <p role="status" data-part="talk-muted" className="mt-2 text-sm text-muted">
          {t("dst.muted")}
        </p>
      ) : null}
      {live.notice && !p ? (
        <p role="status" data-part="talk-notice" className="mt-2 text-sm text-muted">
          {live.notice.kind === "checkin" ? t("bv.live.checkin", { n: live.notice.seconds }) : t("bv.live.timer", { time: clock(live.notice.seconds) })}
        </p>
      ) : null}
    </>
  );
}

/** What the plan card says once the owner (or a spoken "yes") has answered, and a refusal of the tap. A made-up conversation keeps its two example lines. */
function PlanAnswered({ live, t }: { live: Live; t: ReturnType<typeof makeT> }) {
  if (live.real) {
    const status = live.planStatus ?? "proposed";
    return (
      <p role="status" data-part="talk-answer" className="text-sm font-semibold text-brand-text">
        {t(`bv.chat.state.${status}`)}
      </p>
    );
  }
  return (
    <p role="status" data-part="talk-answer" className="text-sm font-semibold text-brand-text">
      {t(live.answer === "yes" ? "dst.answer_yes" : "dst.answer_change")}
    </p>
  );
}
const waiting = (live: Live) => (live.real ? (live.planStatus ?? "proposed") === "proposed" : live.answer === null);

/**
 * "Talk live" in place (design system v6): what the command bar shows while it is a live conversation. The real circle (components/v2/Orb) follows the state; a red timer under it; the label "LIVE WITH YOUR ASSISTANT · SPEAKING/LISTENING"; the transcript streams here (the owner's lines small and grey,
 * the assistant's larger, the key numbers in orange); a plan card appears inside with "Yes, start" and "Change". `controls` is the second row: moving sound bars with "Just talk. Interrupt any time.", the language, Mute, Type, End. Voice is mocked on staging (`mock`).
 */
export function TalkLiveBody({ live, words, language, onType, onAttach, mock = !live.real, afterLine = null, variant = "card", appLang = "en", voiceHref }: { /** Where the voice that talks to the owner is chosen: the bar says "Voice" with a Change voice link to it. */ voiceHref?: string; live: Live; /** The bar's "Attach" button (a file goes into the conversation as a typed message while the voice call goes on); absent = no button. */ onAttach?: () => void; words?: Words; /** The app's language: the time phrase of a plan is written in it (the words arrive already in it). */ appLang?: string; language: string; /** Absent: there is nothing to type here, so no button. */ onType?: () => void; mock?: boolean; /** `bar` = inside Today's composer (the final design): the label with a red timer, YOU and YOUR ASSISTANT, the plan card and the control row; the orb is outside. */ variant?: "card" | "bar"; /** Something under a line of the transcript (My assistant: "Teach this" under the assistant's answers); null = nothing */ afterLine?: ((line: TalkLine, index: number) => React.ReactNode) | null }) {
  const t = makeT(words);
  const step = usePlanStep(live);
  if (variant === "bar") return <BarBody live={live} t={t} language={language} onType={onType ?? live.end} onAttach={onAttach} mock={mock} appLang={appLang} voiceHref={voiceHref} />;
  const stateWord = stateWordOf(live, t);
  return (
    <div data-part="talk-live" data-talk-state={live.state} className="flex flex-col gap-4">
      <div className="@container">
      <div className="flex flex-col gap-3 @min-[520px]:flex-row @min-[520px]:items-start @min-[520px]:gap-4">
        <div className="mt-6 flex shrink-0 items-center gap-4 self-center px-1.5 @min-[520px]:flex-col @min-[520px]:gap-1 @min-[520px]:self-auto">
          <Orb px={72} state={ORB[live.state]} halo analyser={live.analyser ?? null} />
          <span data-part="talk-timer" className="font-mono text-sm font-semibold tabular-nums text-red-text">
            {clock(live.seconds)}
          </span>
        </div>
        <div className="min-w-0 flex-1">
          <p data-part="talk-label" className="text-xs font-bold tracking-wider text-red-text">
            <span aria-hidden="true">● </span>
            {t("dst.live_with")} · {stateWord}
          </p>
          <ScrollBox live={live} t={t} expandable className="mt-2 flex flex-col gap-2 overflow-y-auto">
            {live.lines.map((l, i) => (
              <div key={i}>
                <Bubble l={l} t={t} />
                {afterLine ? afterLine(l, i) : null}
              </div>
            ))}
          </ScrollBox>
          <StepLine live={live} t={t} />
          <Notes live={live} t={t} />
          {live.plan ? (
            <div data-part="talk-plan" className="mt-3 rounded-xl border border-brand-edge bg-brand-bg p-3">
              {isReal(live.plan) ? (
                <>
                  <p className="text-sm font-bold">{live.plan.what}</p>
                  {live.plan.summary ? <p className="mt-1 text-sm text-muted">{live.plan.summary}</p> : null}
                  {step.big ? <BigFigures plan={live.plan} t={t} /> : <p className="mt-1 text-sm text-muted">{planFacts(live.plan, t).join(" · ")}</p>}
                  {step.big ? <p className="mt-1 text-sm text-muted">{planFacts(live.plan, t).filter((f) => f !== live.plan?.cost).join(" · ")}</p> : null}
                  <PlanWhenLine plan={live.plan} appLang={appLang} />
                  <PlanExtraLines plan={live.plan} t={t} {...(live.askConsent ? { onAskConsent: live.askConsent } : {})} />
                </>
              ) : (
                <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-2">
                  {(
                    [
                      ["dst.plan.what", live.plan.what],
                      ["dst.plan.time", live.plan.time],
                      ["dst.plan.cost", live.plan.cost],
                      ["dst.plan.hours", live.plan.hours],
                    ] as const
                  ).map(([k, v]) => (
                    <div key={k} className="flex gap-2">
                      <dt className="shrink-0 text-muted">{t(k)}</dt>
                      <dd className="font-semibold">
                        <Line text={v} />
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
              {waiting(live) && planBlocked(live.plan) ? (
                <p data-part="plan-blocked" role="note" className="m-0 mt-2 basis-full text-sm font-semibold text-ink">
                  {t(planBlocked(live.plan) ?? "pc.block.other")}
                </p>
              ) : null}
              {waiting(live) && step.confirming && !planBlocked(live.plan) ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  <SecondStep plan={live.plan} t={t} step={step} busy={!!live.planBusy} />
                </div>
              ) : waiting(live) ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {planBlocked(live.plan) ? null : (
                    <button type="button" disabled={live.planBusy} onClick={step.onYes} className={btnMain}>
                    {t(yesKeyOf(live.plan))}
                  </button>
                  )}
                  <button type="button" disabled={live.planBusy} onClick={() => live.decide("change")} className={btnQuiet}>
                    {t("dst.change")}
                  </button>
                </div>
              ) : (
                <div className="mt-3">
                  <PlanAnswered live={live} t={t} />
                </div>
              )}
              {live.planError ? (
                <p role="alert" data-part="talk-plan-error" className="mt-2 text-sm font-medium text-red-text">
                  {t(live.planError, capVars(live.plan))}
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
      </div>
      {/* the buttons stay on the screen while a tall conversation is read (above the phone's bottom bar) */}
      <div data-part="talk-controls" className="sticky bottom-16 z-10 flex flex-wrap items-center gap-3 border-t border-line bg-surface py-3 sm:bottom-0">
        <span className="hidden sm:contents">
          <LevelBars analyser={live.analyser} />
          <span className="min-w-0 basis-full text-sm text-muted">{t("dst.just_talk")}</span>
        </span>
        {live.real && live.state === "speaking" && live.bargeIn ? (
          <button type="button" onClick={live.bargeIn} data-part="talk-interrupt" className={btnQuiet}>
            {t("dst.interrupt")}
          </button>
        ) : null}
        <SessionLanguage live={live} t={t} label={language} />
        <button type="button" aria-pressed={live.muted} onClick={live.toggleMute} className={btnQuiet}>
          {t(live.muted ? "dst.unmute" : "dst.mute")}
        </button>
        {onType ? (
          <button type="button" onClick={onType} className={btnQuiet}>
            {t("dst.type")}
          </button>
        ) : null}
        <button type="button" onClick={live.end} className="inline-flex min-h-11 items-center rounded-lg bg-red-text px-4 text-sm font-semibold text-bg">
          {t("dst.end")}
        </button>
      </div>
      {mock ? <p className="text-xs text-muted">{t("dst.mock")}</p> : null}
    </div>
  );
}

/** The live conversation as Today's composer draws it (the final design): inside the glass box, the label with a red timer, YOU and YOUR ASSISTANT, the plan card and the control row. The orb is OUTSIDE the box and follows the conversation. Same state and lines as the card; only the layout differs. */
/**
 * One line of the live conversation as a chat bubble (owner, 26 Nov 2026): the OWNER's words on the right in a bordered bubble (the same look as the thread after the session ends), the assistant's on the left in its own bubble; words still being heard in a lighter, dashed one; "Interrupted" a small tag under the bubble.
 * Who is speaking is said to screen readers (the visible "YOU / YOUR ASSISTANT" labels are gone: the side and the colour say it).
 */
function Bubble({ l, t }: { l: TalkLine; t: ReturnType<typeof makeT> }) {
  const mine = l.who === "owner";
  return (
    <div data-who={l.who} data-interim={l.interim ? "true" : undefined} className={`flex flex-col ${mine ? "items-end" : "items-start"}`}>
      <p className={`m-0 max-w-[88%] rounded-xl px-3.5 py-2 [overflow-wrap:anywhere] ${mine ? "border border-line bg-surface text-base leading-[1.45] text-ink" : "bg-surface-2 text-[17px] font-medium leading-[1.45] text-ink"} ${l.interim ? "border-dashed opacity-70" : ""}`}>
        <span className="sr-only">{t(mine ? "tv6.talk.you" : "tv6.talk.assistant")}: </span>
        <Line text={l.text} />
      </p>
      {l.cut ? <small data-part="interrupted" className="mt-0.5 text-xs font-medium text-muted">{t("bv.live.interrupted")}</small> : null}
    </div>
  );
}

/** The transcript's own scrolling box: it follows the newest line, and a reader who scrolled up on purpose gets a "↓ New" pill instead (owner, 14 Nov). */
function ScrollBox({ live, t, className, expandable = false, children }: { live: Live; t: ReturnType<typeof makeT>; className: string; /** the practice card: the box grows with the talk, and "Expand" makes it tall (owner, 30 Nov: it was small and clipped long lines) */ expandable?: boolean; children: React.ReactNode }) {
  const last = live.lines[live.lines.length - 1];
  const [big, setBig] = useExpanded();
  const id = React.useId();
  // (the height is part of what is drawn: after Expand or Collapse someone at the bottom is still at the bottom)
  const { ref, onScroll, unseen, toBottom } = useStickyScroll<HTMLDivElement>(`${live.lines.length}:${last ? last.text.length : 0}`);
  // as tall as the talk needs, up to a good part of the screen; the orb above and the buttons below stay on the screen
  // (the numbers taken off are what else is on the screen with it, measured at 360 x 780 and 1440 x 900, so that neither the buttons nor the newest line is covered)
  const size = !expandable ? "" : big ? "scroll-mt-20 h-[max(16rem,min(75dvh,calc(100dvh-22rem)))] max-h-[85dvh] sm:h-[max(16rem,min(75dvh,calc(100dvh-19rem)))] sm:resize-y" : "max-h-[max(12rem,min(45dvh,calc(100dvh-31.5rem)))] sm:max-h-[max(14rem,min(45dvh,calc(100dvh-24rem)))]";
  const toggle = () => {
    if (ref.current) ref.current.style.height = ""; // a height dragged by hand does not survive a change of size
    setBig(!big);
    // a taller box is brought up the screen, so that it and the buttons are seen together
    if (!big) requestAnimationFrame(() => ref.current?.scrollIntoView?.({ block: "start" }));
  };
  return (
    <div className="relative">
      {expandable ? (
        <div className="mt-1 flex justify-end">
          <button type="button" aria-expanded={big} aria-controls={id} onClick={toggle} data-part="talk-expand" className="inline-flex min-h-11 items-center text-sm font-semibold text-muted underline underline-offset-4">
            {t(big ? "dst.collapse" : "dst.expand")}
          </button>
        </div>
      ) : null}
      <div ref={ref} onScroll={onScroll} id={id} data-part="talk-lines" data-size={expandable ? (big ? "big" : "grows") : undefined} aria-live="polite" tabIndex={0} className={`${className} ${size}`}>
        {children}
      </div>
      <NewPill below unseen={unseen} onClick={toBottom} label={t("tv6.talk.new")} />
    </div>
  );
}

function BarBody({ live, t, language, onType, onAttach, mock, appLang, voiceHref }: { live: Live; t: ReturnType<typeof makeT>; language: string; onType: () => void; onAttach?: () => void; mock: boolean; appLang: string; voiceHref?: string }) {
  const step = usePlanStep(live);
  const stateWord = stateWordOf(live, t);
  return (
    <div data-part="talk-live" data-variant="bar" data-talk-state={live.state}>
      <div className="px-[22px] pb-3 pt-5">
        <div className="flex items-center justify-between gap-3">
          <p data-part="talk-label" className="text-[11.5px] font-bold uppercase tracking-[0.1em] text-red-text">
            <span aria-hidden="true" className="mr-2 inline-block size-2 rounded-full bg-red-text align-[1px] shadow-[0_0_0_4px_rgba(251,113,133,0.2)]" />
            {t("dst.live_with")} · {stateWord}
          </p>
          <span data-part="talk-timer" className="inline-flex items-center gap-1 rounded bg-red-text px-2.5 py-0.5 font-mono text-[11.5px] font-extrabold tabular-nums text-bg">
            <span aria-hidden="true">●</span>
            {clock(live.seconds)}
          </span>
        </div>
        <div className="min-w-0">
          {voiceHref ? (
            <p data-part="talk-voice" className="m-0 mt-1 text-[13px] text-muted">
              {t("tv6.talk.voice")} <a href={voiceHref} className="font-semibold text-brand-text underline underline-offset-2">{t("tv6.talk.voice.change")}</a>
            </p>
          ) : null}
          <ScrollBox live={live} t={t} className="mt-2 flex max-h-72 flex-col gap-2 overflow-y-auto">
            {live.lines.map((l, i) => (
              <Bubble key={i} l={l} t={t} />
            ))}
          </ScrollBox>
          <StepLine live={live} t={t} />
          <Notes live={live} t={t} />
          {live.plan ? (
            <div data-part="talk-plan" className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface-2 py-2.5 pl-3.5 pr-2.5">
              <span aria-hidden="true">📋</span>
              <div className="min-w-0 flex-1 basis-48">
                <p className="text-sm font-bold">{live.plan.what}</p>
                {isReal(live.plan) ? (
                  <>
                    {live.plan.summary ? <p className="text-[12.5px] text-muted">{live.plan.summary}</p> : null}
                    {step.big ? <BigFigures plan={live.plan} t={t} /> : null}
                    <p className="text-[12.5px] text-muted">{planFacts(live.plan, t).filter((f) => !step.big || f !== live.plan?.cost).join(" · ")}</p>
                    <PlanWhenLine plan={live.plan} appLang={appLang} />
                    <PlanExtraLines plan={live.plan} t={t} {...(live.askConsent ? { onAskConsent: live.askConsent } : {})} />
                  </>
                ) : (
                  <p className="text-[12.5px] text-muted">
                    <Line text={live.plan.time} /> · <Line text={live.plan.cost} /> · {t("dst.plan.hours").toLowerCase()} <Line text={live.plan.hours} />
                  </p>
                )}
              </div>
              {waiting(live) && planBlocked(live.plan) ? (
                <p data-part="plan-blocked" role="note" className="m-0 mt-2 basis-full text-sm font-semibold text-ink">
                  {t(planBlocked(live.plan) ?? "pc.block.other")}
                </p>
              ) : null}
              {waiting(live) && step.confirming && !planBlocked(live.plan) ? (
                <SecondStep plan={live.plan} t={t} step={step} busy={!!live.planBusy} mainClass="inline-flex min-h-11 items-center rounded-xl border border-brand-edge bg-brand px-3.5 text-[13.5px] font-bold text-on-brand hover:brightness-95 disabled:opacity-60" quietClass="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface px-3.5 text-[13.5px] font-bold text-ink hover:bg-surface-2 disabled:opacity-60" />
              ) : waiting(live) ? (
                <>
                  {planBlocked(live.plan) ? null : (
                    <button type="button" disabled={live.planBusy} onClick={step.onYes} className="inline-flex min-h-11 items-center rounded-xl border border-brand-edge bg-brand px-3.5 text-[13.5px] font-bold text-on-brand hover:brightness-95 disabled:opacity-60">
                    {t(yesKeyOf(live.plan))}
                  </button>
                  )}
                  <button type="button" disabled={live.planBusy} onClick={() => live.decide("change")} className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface px-3.5 text-[13.5px] font-bold text-ink hover:bg-surface-2 disabled:opacity-60">
                    {t("dst.change")}
                  </button>
                </>
              ) : (
                <PlanAnswered live={live} t={t} />
              )}
              {live.planError ? (
                <p role="alert" data-part="talk-plan-error" className="basis-full text-sm font-medium text-red-text">
                  {t(live.planError, capVars(live.plan))}
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
      <div data-part="talk-controls" className="flex flex-wrap items-center gap-2.5 border-t border-line py-3 pl-5 pr-3.5">
        <LevelBars analyser={live.analyser} />
        <span className="min-w-0 flex-1 text-sm text-muted">{t("dst.just_talk")}</span>
        {live.real && live.state === "speaking" && live.bargeIn ? (
          <button type="button" onClick={live.bargeIn} data-part="talk-interrupt" className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface-2 px-3.5 text-sm font-bold text-ink hover:bg-surface">
            {t("dst.interrupt")}
          </button>
        ) : null}
        <SessionLanguage live={live} t={t} label={language} bar />
        <button type="button" aria-pressed={live.muted} onClick={live.toggleMute} className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface-2 px-3.5 text-sm font-bold text-ink hover:bg-surface">
          {t(live.muted ? "dst.unmute" : "dst.mute")}
        </button>
        <button type="button" onClick={onType} className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface-2 px-3.5 text-sm font-bold text-ink hover:bg-surface">
          {t("dst.type")}
        </button>
        {onAttach ? (
          <button type="button" data-part="talk-attach" onClick={onAttach} className="inline-flex min-h-11 items-center rounded-xl border border-line bg-surface-2 px-3.5 text-sm font-bold text-ink hover:bg-surface">
            {t("dst.attach")}
          </button>
        ) : null}
        <button type="button" onClick={live.end} className="inline-flex min-h-11 items-center rounded-xl bg-red-text px-5 text-sm font-extrabold text-bg">
          {t("dst.end")}
        </button>
      </div>
      {mock ? <p className="px-5 pb-3 text-xs text-muted">{t("dst.mock")}</p> : null}
    </div>
  );
}
