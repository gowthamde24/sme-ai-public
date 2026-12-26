"use client";

import { fmtMinutes } from "@/lib/jobs/clock";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { LANGS, LANGUAGE_NAMES, type Lang } from "@/i18n/lang";
import { LANG_COOKIE, readLang, serializePreference } from "@/i18n/preferences";

import { Orb } from "@/components/v2/Orb";
import { orbStateOf } from "../mark/AgentMark";
import type { AiMood } from "../mark/mood";
import { say, type TodayWords } from "../today/today-words";
import { card, primary, quiet, secondary } from "../visits/styles";
import { HoursStep } from "./HoursStep";
import type { SareeStep as SareeStepType } from "./SareeStep";
import { AddressStep, AskStep, CallbackStep, NameStep, PricesStep, PromisesStep, SellStep } from "./GuidedSteps";
import { GUIDED, NEW_GUIDED, stepsOf, type GuidedId, type GuidedLocal, type StepId } from "./guided-steps";
import type { Local } from "./setup-logic";
import type { SetupActions, SetupFacts } from "./types";
import type { Uploader } from "../catalogue/catalogue-types";
import type { preparePhoto } from "../catalogue/prepare-photo";

const MOOD: Record<StepId, AiMood> = { shop: "idle", name: "listening", address: "listening", hours: "listening", saree: "listening", sell: "listening", prices: "listening", promises: "listening", callback: "listening", ask: "answering", agent: "answering", ready: "answering" };
const TITLE: Record<StepId, string> = { shop: "setup.s1.title", name: "gs.name.title", address: "gs.address.title", hours: "setup.s2.title", saree: "setup.s3.title", sell: "gs.sell.title", prices: "gs.prices.title", promises: "gs.promises.title", callback: "gs.callback.title", ask: "gs.ask.title", agent: "setup.s4.title", ready: "setup.ready.title" };
const isGuided = (id: StepId): id is GuidedId => (GUIDED as readonly string[]).includes(id);

// The first saree (its photo upload and shrinking, the catalogue's words) is a chunk of its own: only a catalogue shop opens that step, so the wizard does not carry it for everyone. Asked for when the wizard
// first shows a workspace that has the step (the person reaches it a few screens later), drawn with a short "getting ready" line if it is not there yet. `preloadSaree` lets a test have it ready.
type SareeMod = { SareeStep: typeof SareeStepType };
let sareeMod: SareeMod | null = null;
let sareeAsked: Promise<SareeMod> | null = null;
export function preloadSaree(): Promise<SareeMod> {
  sareeAsked ??= import("./SareeStep").then((m) => (sareeMod = m));
  return sareeAsked;
}
function LazySaree(props: React.ComponentProps<typeof SareeStepType> & { waiting: string }) {
  const { waiting, ...rest } = props;
  const [mod, setMod] = React.useState<SareeMod | null>(() => sareeMod);
  React.useEffect(() => {
    if (mod) return;
    let live = true;
    void preloadSaree().then((m) => live && setMod(m));
    return () => {
      live = false;
    };
  }, [mod]);
  return mod ? (
    <mod.SareeStep {...rest} />
  ) : (
    <p role="status" aria-live="polite" className="text-base text-muted">
      {waiting}
    </p>
  );
}

/**
 * The first-run setup (job BJ; guided setup v1, 22 Dec 2026): shown to the Owner of a brand-new workspace instead of an empty Today (and on its own page, /setup), until it is finished or skipped. One plain question at a time (the steps of `stepsOf`, then "You're ready"), each one
 * saving through an API that already exists; a step can be skipped and the setup left ("Set up later") and picked up again from the checklist on Today. The step the person is on is remembered on this
 * device, so closing the tab and coming back resumes. Inviting the family is not a step: the API has no invitation route yet.
 */
export function SetupWizard({ base, lang, facts, local, gs = NEW_GUIDED, setGs = () => undefined, words, actions, step: stepAsked, goTo, onSkip, onFinish, uploader, prepare, missing = null, start = null, door = null }: { /** The last screen's way to the four ticks that open the shop for real customers (`doorNote`); null when they are done or not the Owner's. */ door?: React.ReactNode; base: string; lang: Lang; facts: SetupFacts; local: Local; /** what this device remembers of the guided questions (guided-store.ts); the first-run setup on Today has none */ gs?: GuidedLocal; setGs?: (patch: Partial<GuidedLocal>) => void; words: TodayWords; actions: SetupActions; step: number; goTo: (step: number, patch?: Partial<Local>) => void; onSkip: () => void; onFinish: () => void; uploader?: Uploader; prepare?: typeof preparePhoto; /** The first screen's place for the "one go" start (`OneGoStart`, components/v2/app/setup/onego/, built by another track): drawn above the language choice; nothing when null. */ start?: React.ReactNode; /** The last screen's "what your assistant knows / what is still missing" list: built by another track; this is only its place (nothing is drawn when it is null). */ missing?: React.ReactNode }) {
  const steps = stepsOf(facts);
  const step = Math.min(Math.max(stepAsked, 0), steps.length - 1);
  const id = steps[step];
  const NUMBERED = steps.length - 1;
  const [profile, setProfile] = React.useState(facts.profile ?? null); // what the name step saved is what the address step sends with it
  const [talk, setTalk] = React.useState(facts.talk ?? null); // what the never-say question saved is what a second save sends back
  const [callback, setCallback] = React.useState(facts.callback ?? null);
  const [itemId] = React.useState<string>(() => crypto.randomUUID()); // the saree's id: made once, so a second press of "Add this saree" is a retry
  const hasSaree = steps.includes("saree");
  React.useEffect(() => {
    if (hasSaree) void preloadSaree();
  }, [hasSaree]);
  const headingRef = React.useRef<HTMLHeadingElement>(null);
  React.useEffect(() => {
    headingRef.current?.focus({ preventScroll: false });
  }, [id]);
  React.useEffect(() => {
    if (id === "agent" && !local.agentSeen) goTo(step, { agentSeen: true });
  }, [id, local.agentSeen, goTo, step]);

  const numbered = step < NUMBERED;
  const titleKey = TITLE[id];
  // the names of "What do you sell?" are only on this device until each has its price (the next question saves them): not "saved" before that
  const namesOnly = id === "sell" && gs.saved.includes(id) && !(gs.names.length > 0 && gs.names.every((n) => n.saved));
  const savedHere = isGuided(id) && gs.saved.includes(id) && !namesOnly;
  /** A guided question was saved: remember it on this device and go on. */
  const savedAndOn = (patch: Partial<GuidedLocal> = {}) => {
    setGs({ ...patch, saved: isGuided(id) && !gs.saved.includes(id) ? [...gs.saved, id] : gs.saved });
    goTo(step + 1);
  };
  const hoursDone = facts.hours?.saved === true || local.hoursDone;
  const sareeDone = (facts.sarees ?? 0) > 0 || local.sareeDone;
  const sending = facts.sending;
  const q = (s: string) => say(words, s, { shop: facts.shop });

  return (
    <section aria-labelledby="setup-h" data-setup="wizard" className="mx-auto flex w-full max-w-2xl flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        {numbered ? (
          <ol aria-label={say(words, "setup.progress")} className="flex min-w-0 flex-1 items-center gap-1.5">
            {steps.slice(0, NUMBERED).map((s, i) => (
              <li key={s} aria-current={i === step ? "step" : undefined} className={`h-2 min-w-2 max-w-8 flex-1 rounded-full ${i < step ? "bg-brand" : i === step ? "bg-brand-text" : "bg-line"}`}>
                <span className="sr-only">{say(words, "setup.step", { n: i + 1, total: NUMBERED })}</span>
              </li>
            ))}
          </ol>
        ) : (
          <span />
        )}
        {id !== "ready" ? (
          <button type="button" onClick={onSkip} className={quiet}>
            {say(words, "setup.later")}
          </button>
        ) : null}
      </div>

      <div className={`${card} gap-5`}>
        {/* the first screen a new owner sees: the circle, centred and big, with the welcome (job DM); the later steps keep it small beside the title */}
        <div className={id === "shop" ? "flex flex-col items-center gap-5 py-2 text-center" : "flex items-center gap-4"} data-part={id === "shop" ? "welcome" : undefined}>
          {id === "shop" ? <Orb px={120} state="ambient" halo /> : <Orb px={72} state={orbStateOf(MOOD[id])} halo={MOOD[id] === "answering"} />}
          <div className="min-w-0">
            {numbered ? <p className="text-sm font-semibold text-muted">{say(words, "setup.step", { n: step + 1, total: NUMBERED })}</p> : null}
            <h1 id="setup-h" ref={headingRef} tabIndex={-1} className="font-display text-[26px] font-semibold leading-[1.15] outline-none [overflow-wrap:anywhere] md:text-3xl">
              {q(titleKey)}
            </h1>
          </div>
        </div>

        {id === "shop" && start !== null ? <div data-slot="onego-start">{start}</div> : null}
        {id === "shop" ? <ShopStep words={words} lang={lang} q={q} /> : null}
        {id === "callback" ? <p className="text-base text-muted">{say(words, "gs.callback.text")}</p> : isGuided(id) || id === "ask" ? <p className="text-base text-muted">{q(`gs.${id}.text`)}</p> : null}
        {savedHere ? (
          <p role="status" className="rounded-lg border border-green-text bg-green-bg px-3 py-2 text-sm font-medium text-green-text">
            {say(words, "gs.saved")}
          </p>
        ) : null}
        {namesOnly ? <p role="status" className="rounded-lg bg-info-bg px-3 py-2 text-sm font-medium text-info-text">{say(words, "gs.sell.kept")}</p> : null}
        {id === "name" && profile && actions.saveBusiness ? <NameStep key="name" words={words} profile={profile} save={actions.saveBusiness} onSaved={(p) => { setProfile(p); savedAndOn(); }} /> : null}
        {id === "address" && profile && actions.saveBusiness ? <AddressStep key="address" words={words} profile={profile} save={actions.saveBusiness} onSaved={(p) => { setProfile(p); savedAndOn(); }} /> : null}
        {id === "sell" && facts.sell && facts.sell.style !== "products" ? <SellStep words={words} style={facts.sell.style} names={gs.names} onSaved={(names) => savedAndOn({ names })} /> : null}
        {id === "prices" && facts.sell && facts.sell.style !== "products" && actions.saveEntry ? <PricesStep words={words} style={facts.sell.style} names={gs.names} save={actions.saveEntry} onSaved={(names) => savedAndOn({ names })} onProgress={(names) => setGs({ names })} /> : null}
        {id === "promises" && talk && actions.saveTalk ? <PromisesStep words={words} talk={talk} ideas={facts.neverIdeas} save={actions.saveTalk} onSaved={(t) => { setTalk(t); savedAndOn(); }} /> : null}
        {id === "callback" && callback && actions.saveFollowUp ? <CallbackStep words={words} callback={callback} save={actions.saveFollowUp} onSaved={(c) => { setCallback(c); savedAndOn(); }} onKept={() => goTo(step + 1)} /> : null}
        {id === "ask" && actions.ask ? <AskStep words={words} ask={actions.ask} /> : null}
        {id === "hours" ? (
          <>
            <p className="text-base text-muted">{say(words, "setup.s2.text")}</p>
            <HoursStep words={words} lang={lang} settings={facts.hours?.settings ?? null} saved={hoursDone} closedDates={facts.hours?.settings.closed_dates ?? []} save={actions.saveHours} onSaved={() => goTo(step, { hoursDone: true })} base={base} />
          </>
        ) : null}
        {id === "saree" ? (
          <>
            <p className="text-base text-muted">{say(words, "setup.s3.text")}</p>
            {sareeDone && local.sareeDone ? (
              <p role="status" className="rounded-lg border border-green-text bg-green-bg px-3 py-2 text-sm font-medium text-green-text">
                {say(words, "setup.s3.added")}
              </p>
            ) : (
              <LazySaree waiting={say(words, "setup.loading")} words={words} itemId={itemId} uploadUrl={`${base}/catalogue/${itemId}/photos`} save={actions.saveItem} onAdded={() => goTo(step, { sareeDone: true })} uploader={uploader} prepare={prepare} />
            )}
          </>
        ) : null}
        {id === "agent" ? (
          <div className="flex flex-col gap-3" data-step="agent">
            <p className="text-base">{say(words, "setup.s4.does")}</p>
            <div lang="en" className="rounded-xl border border-line bg-surface-2 p-4">
              <h2 className="text-base font-semibold">{say(words, "setup.s4.waits.title")}</h2>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-base">
                <li>{say(words, "setup.s4.waits.money")}</li>
                <li>{say(words, "setup.s4.waits.complaints")}</li>
                <li>{say(words, "setup.s4.waits.calls")}</li>
              </ul>
            </div>
            <div lang="en" className="rounded-xl border border-line bg-surface-2 p-4" data-setup="sending">
              {sending ? (
                <>
                  <p className="text-base">{sending.auto ? say(words, "agentset.sending.on") : say(words, "setup.s4.auto")}</p>
                  <p className="mt-2 text-sm text-muted">{say(words, "setup.s4.quiet", { start: fmtMinutes(sending.quietStart * 60), end: fmtMinutes(sending.quietEnd * 60) })}</p>
                </>
              ) : (
                <p className="text-base">{say(words, "setup.s4.auto")}</p>
              )}
            </div>
            <p>
              <Link href={`${base}/settings?section=agent`} className={secondary}>
                {say(words, "setup.s4.settings")}
              </Link>
            </p>
          </div>
        ) : null}
        {id === "ready" ? (
          <div className="flex flex-col gap-3" data-step="ready">
            <p className="text-base text-muted">{q("setup.ready.text")}</p>
            {/* the "knows / still missing" list (another track builds it): its one place on this screen */}
            {missing !== null ? <div data-slot="gs-missing">{missing}</div> : null}
            {door}
            <ul className="flex flex-col gap-2">
              {[
                ["setup.ready.a1", base],
                ["setup.ready.a2", `${base}/catalogue/new`],
                ["setup.ready.a3", `${base}?tab=companies`],
              ].map(([key, href]) => (
                <li key={key}>
                  <Link href={href} onClick={onFinish} className="flex min-h-12 items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 text-base font-semibold hover:bg-surface-2">
                    {say(words, key)}
                    <span aria-hidden="true">→</span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
          {step > 0 && id !== "ready" ? (
            <button type="button" onClick={() => goTo(step - 1)} className={secondary}>
              {say(words, "setup.back")}
            </button>
          ) : (
            <span />
          )}
          <div className="flex flex-wrap items-center gap-2">
            {(id === "hours" && !hoursDone) || (id === "saree" && !sareeDone) || (isGuided(id) && !savedHere) ? (
              <button type="button" onClick={() => goTo(step + 1)} className={quiet}>
                {say(words, "setup.skip")}
              </button>
            ) : null}
            {id === "ready" ? (
              <Link href={base} onClick={onFinish} className={primary}>
                {say(words, "setup.ready.go")}
              </Link>
            ) : isGuided(id) && !savedHere ? null : (
              <button type="button" onClick={() => goTo(step + 1)} className={primary}>
                {say(words, "setup.next")}
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

/** Step 1: the language of the app (the same cookie as the language button at the top; the page is drawn again in the chosen language). The shop's name is the one given at sign-up. */
function ShopStep({ words, lang, q }: { words: TodayWords; lang: Lang; q: (k: string) => string }) {
  const router = useRouter();
  const [current, setCurrent] = React.useState<Lang>(lang);
  const [, startTransition] = React.useTransition();
  return (
    <div className="flex flex-col gap-3" data-step="shop">
      <p className="text-base text-muted">{q("setup.s1.text")}</p>
      <fieldset>
        <legend className="mb-1.5 block text-sm font-semibold">{say(words, "setup.s1.lang")}</legend>
        <div className="flex flex-wrap gap-2">
          {LANGS.map((l) => (
            <label key={l} lang={l} className="inline-flex min-h-11 items-center rounded-md border border-edge px-4 text-base has-[:checked]:border-brand-edge has-[:checked]:bg-brand-bg has-[:checked]:font-semibold has-[:checked]:text-brand-text">
              <input
                type="radio"
                name="setup-lang"
                className="sr-only"
                checked={current === l}
                onChange={() => {
                  const next = readLang(l);
                  setCurrent(next);
                  document.cookie = serializePreference(LANG_COOKIE, next, window.location.protocol === "https:");
                  startTransition(() => router.refresh());
                }}
              />
              {LANGUAGE_NAMES[l].native}
            </label>
          ))}
        </div>
        <p className="mt-1.5 text-sm text-muted">{say(words, "setup.s1.lang.help")}</p>
      </fieldset>
    </div>
  );
}
