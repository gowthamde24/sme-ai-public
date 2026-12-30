import { lowPriority } from "@/lib/api/limit";
import { type ReactNode } from "react";

import { KNOWS_WORDS, KnowsCard } from "@/components/v2/app/knows/KnowsList";
import { JobsToday } from "@/components/v2/app/jobs/JobsToday";
import { GetStartedCard } from "@/components/v2/app/today/v6/day-one/GetStartedCard";
import { MorningSection } from "@/components/v2/app/today/v6/MorningSection";
import { doneCount, extraStepViews, pastFirstDay, showChecklist, showChip, stepViews } from "@/components/v2/app/today/v6/day-one/steps";
import { TALK_WORDS } from "@/lib/browser-voice/talk-words";
import { callStatus } from "@/lib/calls/status";
import { todayOpen } from "@/lib/screens/flag";
import type { DayOneIn, LiveCallSeed, V6In } from "@/components/v2/app/today/v6/types";
import { wordsFor } from "@/i18n/app-words";
import { LANGUAGE_NAMES, type Lang } from "@/i18n/lang";
import { ApiAuthError } from "@/lib/api/client";
import { listCalls } from "@/lib/api/calls";
import { readFestivals } from "@/lib/api/job-templates";
import { SampleChip } from "@/components/v2/app/jobs/SampleChip";
import { readJobsToday } from "@/lib/api/jobs";
import { festivalHint } from "@/lib/jobs/festival";
import type { Job } from "@/lib/jobs/types";
import { readKnows } from "@/lib/api/assistant-knows";
import { readMorning, readMorningSteps } from "@/lib/api/morning-steps";
import { readBalance } from "@/lib/balance/source";
import { getProfile } from "@/lib/api/profile";
import { businessLanguage } from "@/lib/assistant/business-language";
import { endDemoCallAction, startDemoCallAction } from "./demo-call-actions";
import { readIsDemo } from "./today-read";
import { workingFrom, type Working } from "@/components/v2/app/today/v6/lower-data";
import { resultsView, type ResultsView } from "@/components/v2/app/today/v6/results-data";
import { appT } from "@/i18n/app";
import { rangeOf } from "@/lib/reports-v6/results";
import { readTasks } from "@/lib/tasks/source";
import { sourceNameOf } from "./lead-desk-today";
import { MOCK_CALL } from "@/lib/calls/mock";
import { answerWord } from "@/lib/assistant-status/answer-word";
import { missingFor } from "@/lib/assistant-status/go-live";
import { phoneWaiting, readDone } from "@/lib/packs/day-one-activation";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { readChoice } from "@/lib/assistant-status/setup-choice";
import { testCallButtons, assistantStatusScreens, callScreens, demoCall, designV6, outreachScreens, taskScreens, firstDayOpen } from "@/lib/screens/flag";
import { readResultsV6 } from "./report/v6-data";
import { readJobSwitchAction, setJobEnabledAction } from "./jobs/actions";
import { changeSearchAction, planJobAction, startPlanAction, testPlanAction } from "./jobs/new/actions";
import { loadNewJobSheetAction } from "./jobs/sheet-actions";

import { dismissChipAction, goLiveAction, skipSetupAction, testNumberAction } from "./day-one-actions";
import { setupCtaOf } from "./setup-cta";
import { readSetupProgress, type SetupProgress } from "./setup-progress";

const early = <V,>(p: Promise<V>): Promise<V> => {
  p.catch(() => undefined);
  return p;
};

/** The pretend calls of staging (CALL_SCREENS=mock): thirteen calls between 9 am and 10:40 am today, so "Your day" has something to show. Made up; never used with the real API. */
function mockCallTimes(now: number): string[] {
  const day = new Date(now + 5.5 * 3600_000).toISOString().slice(0, 10);
  return [5, 12, 18, 22, 25, 33, 40, 44, 50, 58, 65, 72, 80].map((m) => `${day}T${String(9 + Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}:00+05:30`);
}

/** Today's calls (their start times) and the calls that are live now, from the calls list: the same reader as the Calls page's live strip (a row is live when the API says so). A read that fails, or takes longer than 1.5 s, is "not known" (Today never waits for it). The list is the API's newest page: with more calls than a page holds the day shows the newest. */
async function readCalls(token: string, tenantId: string): Promise<{ times: string[]; live: LiveCallSeed[]; transferred: number | null; realCall: boolean } | null> {
  try {
    const page = await Promise.race([listCalls(token, tenantId), new Promise<null>((resolve) => setTimeout(() => resolve(null), 1500))]);
    if (!page) return null;
    // "asked for a person" on the day line = the calls TODAY (India day) where the caller asked for a person; unknown (an API that sends no status) = left out, never the number of cards waiting (owner, 14 Nov)
    // test calls are left out (C1 #1709 test_call, item 17; `sandbox` as before), and a call hung up at once (quick_hangup, item 18) is not a call handled
    const real = page.items.filter((c) => !c.sandbox && !c.testCall);
    const day = new Date(Date.now() + 5.5 * 3600_000).toISOString().slice(0, 10);
    const transferred = real.some((c) => c.status !== null) ? real.filter((c) => callStatus(c) === "asked_person" && new Date(Date.parse(c.createdAt) + 5.5 * 3600_000).toISOString().slice(0, 10) === day).length : null;
    // `realCall` (the example offer's quiet-shop rule) is taken before quick hang-ups are dropped: a caller who hung up at once is still a real caller
    return { transferred, realCall: real.length > 0, times: real.filter((c) => !c.quickHangup).map((c) => c.createdAt), live: page.items.filter((c) => c.live).slice(0, 5).map((c) => ({ id: c.id, who: c.who, elapsedS: c.elapsedS })) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

/** What the dark band (or the day-one checklist) needs besides Today's own data: the words, the language, the business, the checklist or the chip, the demo button and the calls that are live now. */
export type V6Band = Pick<V6In, "words" | "language" | "businessLang" | "shop" | "mockLive" | "demoCall" | "dayOne" | "setupCta" | "chip" | "started" | "knows" | "morning" | "liveCalls" | "answer">;
/** What the sections under the band need: the approved job, this week's results and today's calls (for "Your day"). */
export type V6Lower = Pick<V6In, "working" | "results" | "dayCalls" | "dayTransferred"> & { /** any real call in the list, quick hang-ups included, test calls not (null = not read); for the example offer only */ realCall: boolean | null };

/**
 * Everything the page gives Today for the design system v6 (null where DESIGN_V6 is off), in TWO parts that start at once and share every read: `band` (the words, the business name and language, the day one checklist, which is shown until the assistant is live unless
 * skipped, or the "Finish setup" chip, the demo button and the calls live now) and `lower` (the approved job, this week's results, today's calls for "Your day"). The page draws the band as soon as ITS part is read, and the sections under it when theirs is. `userName` may
 * still be on its way (the checklist greets the person by it, nothing else here needs it).
 * The calls flag `mock` makes pretend calls for the timeline, and `?live=1` a pretend live call (staging); with the real API the calls are read from the calls list and a live call comes from the live-call poll in the browser.
 */
export { businessLanguage } from "@/lib/assistant/business-language";

/** The visits job counts what Today lists (owner, 27 Dec 2026: "2 waiting for you" beside five requests): the number is the rows "Review" opens. null = the list could not be read, then the API's own count stays. */
export function withVisits(jobs: readonly Job[] | null, waiting: number | null): readonly Job[] | null {
  if (!jobs || waiting === null) return jobs;
  return jobs.map((j) => {
    if (j.kind !== "store_visits" || j.needsYou === waiting) return j;
    const status = j.status === "running" && waiting > 0 ? "waiting" : j.status === "waiting" && waiting === 0 ? "running" : j.status;
    return { ...j, needsYou: waiting, status };
  });
}

type V6Args = { /** the visits that wait for a person, as rows on Today */ visitsWaiting?: Promise<number | null>; token: string; tenantId: string; userId?: string; role: "owner" | "admin" | "sales" | "viewer"; lang: Lang; shop: string; userName: string | null | Promise<string | null>; modules: readonly string[]; /** `?setup=1`: the chip's link reopens the checklist. */ setup: string | null; /** `?live=1`: the pretend live call (CALL_SCREENS=mock only). */ live: string | null; base: string };

export function startV6({ token, tenantId, userId = "", role, lang, shop, userName, modules, setup, live, base, visitsWaiting }: V6Args): { band: Promise<V6Band>; lower: Promise<V6Lower>; jobs: Promise<ReactNode> } | null {
  if (!designV6()) return null;
  const manages = role === "owner" || role === "admin";
  const words = wordsFor(lang, ["tv6.", "tm.", ...TALK_WORDS], ["frame.ailight", "mya.g.state.not_live"]);
  const callMode = callScreens();
  const callsAsked = early<{ times: string[]; live: LiveCallSeed[]; transferred: number | null; realCall: boolean } | null>(callMode === "mock" ? Promise.resolve({ times: mockCallTimes(Date.now()), live: [], transferred: null, realCall: true }) : callMode === "on" && (manages || role === "sales") ? readCalls(token, tenantId) : Promise.resolve(null));
  // the business's own language (its profile's first one) is where the command bar's language dropdown starts; a profile that cannot be read leaves it to the app's language
  const profileAsked = early(manages || role === "sales" ? getProfile(token, tenantId).catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : null)) : Promise.resolve(null));
  // the approved job (the tasks API) and this week's sources (the lead report): each on its own, a part that cannot be read is simply not drawn
  const workingAsked = early<Working | null | undefined>(manages && taskScreens() !== "off" ? lowPriority(() => readTasks({ token, tenantId }).then((r) => (r.ok ? workingFrom(r.value) : undefined)).catch(() => undefined)) : Promise.resolve(null));
  const resultsAsked = early<ResultsView>(
    manages && outreachScreens() !== "off"
      ? lowPriority(async () => {
          const r = await readResultsV6({ token, tenantId, userId }, rangeOf("week", Date.now()));
          const tr = appT(lang);
          return resultsView(r.counts, r.sources, (tag) => sourceNameOf((k, v) => tr(k as "frame.notyet", v), tag));
        }).catch((): ResultsView => ({ stages: [], costs: [], unread: true }))
      : Promise.resolve<ResultsView>({ stages: [], costs: [] }),
  );
  // the morning part of Today (C1's today-morning.md): read with the rest, drawn only when the API has it (an older API answers nothing: the page is as it was)
  const morningNode = early(
    lowPriority(() => readMorning(token, tenantId))
      // a billing-exempt workspace (plan early_access; Release 2) is never asked to pay: no credits note, no credits line (asked only when the morning has one)
      .then(async (m) => (m && (m.credits !== null || m.headsUp.some((h) => h.kind === "credits_low")) && (await readBalance(token, tenantId).catch(() => null))?.exempt ? { ...m, credits: null, headsUp: m.headsUp.filter((h) => h.kind !== "credits_low") } : m))
      .then((m): ReactNode => (m ? <MorningSection morning={m} words={words} base={base} lang={lang} /> : null))
      .catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : null)),
  );
  // what the phone assistant knows and what is missing (Owner and Admin only: nobody else's page asks); not there, unreadable or slower than 1.5 s = no card, and Today never waits for it
  const knowsAsked = early(manages ? Promise.race([readKnows(token, tenantId), new Promise<null>((resolve) => setTimeout(() => resolve(null), 1500))]) : Promise.resolve(null));
  const knowsNode = early<ReactNode>(knowsAsked.then((k) => (k ? <KnowsCard knows={k} words={wordsFor(lang, KNOWS_WORDS)} lang={lang} base={base} owner={role === "owner"} hasCatalogue={modules.includes("catalogue")} /> : null)));
  const band = early(
    (async (): Promise<V6Band> => {
      const [status, choice, profile, progress] = await Promise.all([readAssistantStatus(token, tenantId), readChoice(tenantId), profileAsked, role === "owner" ? readSetupProgress(tenantId) : Promise.resolve<SetupProgress>("done")]);
      const missing = (await missingFor(status, shop)) ?? [];
      // an assistant whose status cannot be known is taken as live: no checklist is drawn on a guess
      const isLive = pastFirstDay(status?.state ?? null);
      const checklist = showChecklist({ live: isLive, choice, reopen: setup === "1", manages });
      const wantDone = status !== null && manages && (checklist || choice !== "dismissed");
      const done = wantDone && status ? await readDone(token, tenantId, shop, modules, status, missing) : null;
      // the phone step while the number is being set up or switched on (C1's `phone_number_state`): waiting, never done (18 Dec 2026)
      const steps = done ? stepViews(done, base, modules.includes("catalogue"), { phone: phoneWaiting(status) }) : null;
      const count = steps ? doneCount(steps) : 0;
      // ONE way to start the setup (planner, 25 Dec 2026: two starts with two different times stood here): while the big button is drawn, neither the first-day checklist nor "Finish setup" is; `?setup=1` asks for the checklist itself.
      // the setup button follows the same knows read as the card below (the band waits for it anyway): no read of its own
      const setupCta = setup === "1" ? null : setupCtaOf({ owner: role === "owner", done, progress, catalogue: modules.includes("catalogue"), lang, base, knows: role === "owner" ? await knowsAsked.catch(() => null) : null });
      const dayOne: DayOneIn | null =
        checklist && steps && !setupCta
          ? {
              name: (await userName) ?? shop,
              steps,
              canGoLive: missing.length === 0,
              missing: missing.filter((m): m is "business_name" | "phone_number" => m === "business_name" || m === "phone_number"),
              actions: { skip: skipSetupAction.bind(null, tenantId), goLive: goLiveAction.bind(null, tenantId), testNumber: manages && assistantStatusScreens() === "mock" ? testNumberAction.bind(null, tenantId) : null },
              helpHref: "/app/support/whatsapp?page=today",
              testCallHref: testCallButtons() ? `${base}/calls` : `${base}/my-assistant`,
              ...(firstDayOpen() ? { open: true } : {}),
            }
          : null;
      const showStarted = steps !== null && !setupCta && showChip({ done: count, choice, checklistShown: checklist, manages });
      const extra = showStarted ? extraStepViews(await readMorningSteps(token, tenantId), base) : [];
      const started: ReactNode = steps && showStarted ? <GetStartedCard steps={[...steps, ...extra]} words={words} dismiss={dismissChipAction.bind(null, tenantId)} /> : null;
      const mockOn = callMode === "mock";
      const calls = await callsAsked;
      return {
        words,
        language: LANGUAGE_NAMES[lang].native,
        businessLang: businessLanguage(profile?.languages ?? []),
        shop,
        liveCalls: calls ? calls.live : [],
        // the header says "Ready to answer" only while the assistant is live (planner, 18 Dec 2026); `missing` as the checklist reads it (the API's own list, or the mock's)
        answer: answerWord(status && { ...status, missing }),
        mockLive: mockOn && live === "1" ? { caller: MOCK_CALL.callee } : null,
        demoCall: manages && demoCall() && (await readIsDemo(token, tenantId, shop)) ? { start: startDemoCallAction.bind(null, tenantId), end: endDemoCallAction.bind(null, tenantId) } : null,
        dayOne,
        setupCta,
        chip: null,
        started,
        knows: await knowsNode,
        morning: await morningNode,
        ...(todayOpen() ? { open: true } : {}),
      };
    })(),
  );
  const lower = early(
    (async (): Promise<V6Lower> => {
      const calls = await callsAsked;
      return { working: await workingAsked, results: await resultsAsked, dayCalls: calls ? calls.times : null, dayTransferred: calls ? calls.transferred : null, realCall: calls ? calls.realCall : null };
    })(),
  );
  // JOBS: "Running now" under Needs you (null when JOBS is off or the API has no jobs yet); asked at once with the rest, and a read that fails draws nothing
  const jobs = early(
    Promise.all([lowPriority(() => readJobsToday(token, tenantId)), manages ? lowPriority(() => readFestivals(token, tenantId)).catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : null)) : Promise.resolve(null), visitsWaiting ?? Promise.resolve(null)])
      .then(([r, festivals, waitingVisits]): ReactNode => {
        const list = withVisits(r?.jobs ?? null, waitingVisits);
        // "New job" (the sheet) and the festival suggestion are the Owner's and an Admin's; the sheet's own code is a lazy chunk, so Today ships only the button
        const sheet = manages ? { actions: { plan: planJobAction.bind(null, tenantId), start: startPlanAction.bind(null, tenantId), test: testPlanAction.bind(null, tenantId), search: changeSearchAction.bind(null, tenantId), load: loadNewJobSheetAction.bind(null, tenantId) }, festival: festivalHint(festivals, lang, new Date()) } : null;
        // an own message WhatsApp sent back is one row that opens Chats > Templates (Owner and Admin: only they can change it)
        const messagesToChange = manages ? (r?.needsYou ?? []).filter((n) => n.code === "message_needs_change" && n.target.type === "message").length : 0;
        if (!list || list.length === 0) return null;
        const words = wordsFor(lang, ["jobs."]);
        const section = <JobsToday jobs={list} words={words} base={base} actions={manages ? { setEnabled: setJobEnabledAction.bind(null, tenantId), look: readJobSwitchAction.bind(null, tenantId) } : null} sheet={sheet} messagesToChange={messagesToChange} open={todayOpen()} />;
        // the staging preview, "my business" (lib/screens/preview.ts): jobs drawn from the sample data (the route is not there yet) say so
        return list.some((j) => j.sample) ? (
          <>
            <p data-part="sample-today" className="m-0 mb-2">
              <SampleChip words={words} note />
            </p>
            {section}
          </>
        ) : (
          section
        );
      })
      .catch((e): ReactNode => (e instanceof ApiAuthError ? Promise.reject(e) : null)),
  );
  return { band, lower, jobs };
}

/** The two parts together, for a caller that wants Today's whole v6 input at once (the tests of it, the pages that wait for everything). */
export async function readV6(args: V6Args): Promise<V6In | null> {
  const started = startV6(args);
  if (!started) return null;
  const [band, lower, jobs] = await Promise.all([started.band, started.lower, started.jobs]);
  return { ...band, ...lower, jobs };
}

