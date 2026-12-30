import type { WorkspacePack } from "@/lib/packs/types";
import { redirect } from "next/navigation";

import { todayChips, type ChipKey } from "@/components/v2/app/today/ask/ask-chips";
import { TodayView } from "@/components/v2/app/today/TodayView";
import { doorNote } from "@/components/v2/app/door/DoorNote";
import type { TodayActions } from "@/components/v2/app/today/actions-types";
import type { Role, T } from "@/components/v2/app/today/types";
import { appDict, appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { pageMain, pageMainToday } from "@/components/v2/app/ui";
import { ActivationIntro } from "./activation-intro";
import { ExampleBanner, type ExampleNotice } from "@/components/v2/app/start/ExampleBanner";
import { readActivation, stepChecks, usesChecklist, type Activation } from "@/lib/packs/activation";
import { readHidden, withoutHidden } from "@/lib/packs/hidden-steps";
import { setStepHiddenAction } from "./start-hide-actions";
import { leadDeskSteps } from "@/lib/packs/lead-activation";
import { getExampleStatus } from "@/lib/api/example-data";
import { readPackCached } from "@/lib/packs/read";
import { readIsDemo } from "./today-read";
import { readPackCards } from "@/lib/packs/pack-cards";
import { hasModule } from "@/lib/packs/has";
import { LiveNowCard } from "@/components/v2/app/call/LiveNowCard";
import { MOCK_CALL } from "@/lib/calls/mock";
import { LANGUAGE_NAMES } from "@/i18n/lang";
import { aiTeamScreens, appV4, assistantWorkScreens, callScreens, designV6, leadsScreens, outcomeScreens, outreachScreens, taskScreens, todayV5, firstRunType } from "@/lib/screens/flag";
import type { V6In } from "@/components/v2/app/today/v6/types";
import { composeToday } from "./today-compose";
import { todayActionsFor } from "./today-bind";
import { startBriefing as briefingOnce } from "./today-briefing-once";
import { mark, timed } from "@/lib/observe/server-timing";
import { streamedToday } from "./today-stream";
import { primeTodaySummary, summaryInclude, summarySkip } from "@/lib/api/today-summary";

import { planOrReport, todayHero } from "./today-hero";
import { OutcomesToday } from "@/components/v2/app/outcomes/OutcomesToday";
import { wordsFor } from "@/i18n/app-words";
import { readOutcomeTotals } from "@/lib/outcomes/source";
import { getNavCounts } from "@/lib/api/nav-counts";
import { formatRupeesShort } from "@/lib/money";
import { withModuleT } from "@/lib/packs/module-words";
import { withPackT } from "@/lib/packs/resolve";
import { withVisitWords } from "@/lib/packs/visit-words";
import { loadExampleAction, removeExampleAction, resetExampleAction } from "./start/actions";

import { SetupGate } from "@/components/v2/app/setup/SetupGate";
import type { SetupActions } from "@/components/v2/app/setup/types";
import { saveItemAction } from "./catalogue/catalogue-actions";
import { readSetupFacts } from "./setup-data";
import { topupsToday } from "./topups-today";
import { setupWords } from "./setup-words";
import { readLeadDesk, sourceNameOf } from "./lead-desk-today";
import { readFinderNeeds } from "./lead-finder-today";
import { readFinderAccessCached } from "../../frame-data";
import { audienceModules } from "@/lib/lead-finder/types";
import { readTemplates } from "@/lib/lead-desk/source";
import { readOffersWaiting } from "./offers-waiting";
import { readDisplayName, readToday } from "./today-data";
import { standupToday } from "./ai-team/standup-today";
import { saveHoursAction } from "./visits/visits-actions";

/** The hour in India, where the business is: the greeting does not depend on the server's clock zone. */
function hourInIndia(now = new Date()): number {
  return Number(new Intl.DateTimeFormat("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: "Asia/Kolkata" }).format(now));
}

/** Starts a read NOW and hands the promise on: a rejection that arrives while the page is still waiting for something else is not lost (the same promise is awaited where it is used, and raises there). */
const early = <V,>(promise: Promise<V>): Promise<V> => {
  promise.catch(() => undefined);
  return promise;
};

/** The moment the screen is drawn (ms): read here, once, so the greeting, the date and the times on the cards agree. */
const clock = (): number => Date.now();

/** The default screen of a workspace (the home with no `?tab=`): Today. The records tables are Customers and Leads (`?tab=`). Server side; the page has already run requireUser and fetchTenant. */
export async function TodayScreen({ briefing: briefingGiven, pack: packGiven, accessToken, userId, tenantId, role, shop = "", example = null, kept = 0, setup: setupParam = null, liveParam = null }: { /** The business type, asked by the page beside the workspace read (once per request: this takes that very read). */ pack?: Promise<WorkspacePack | null>; /** C1's small briefing read, started by the page at its top. */ briefing?: Promise<import("@/lib/api/today-briefing").TodayBriefing | null>;  /** `?setup=1` (the "Finish setup" chip): the day-one checklist again (design system v6). */ setup?: string | null; /** `?live=1` (staging with CALL_SCREENS=mock): the pretend live call in the status card. */ liveParam?: string | null; accessToken: string; userId: string; tenantId: string; role: Role; /** The business's name (the setup wizard greets it). */ shop?: string; /** The result of the last "example data" press (carried in the address by the action; job CL). */ example?: string | null; /** Sample rows that stayed because they were used (with `example=removed`). */ kept?: number }) {
  mark("today_start"); // (SERVER_TIMING=1 only)
  // C1's small briefing read (about 150 bytes) needs nothing of the reads below, so it starts FIRST, together with them: its 300 ms wait further down used to begin only after the Lead Finder's access and the lead templates had been read (C2, 19 Nov 2026). Same reads, same answers, started earlier.
  const briefing = early(designV6() && role !== "viewer" ? timed("briefing", () => briefingGiven ?? briefingOnce(accessToken, tenantId)) : Promise.resolve(null));
  // the reads that need nothing of each other start together: the language, the business type, the Lead Finder's access and the list of lead templates (they were awaited one after another: about three round trips before the page could start)
  const templatesAsked = early(readTemplates());
  const finderAsked = early(role === "viewer" ? Promise.resolve(null) : readFinderAccessCached(accessToken, tenantId).catch(() => null));
  const [lang, pack] = await Promise.all([getLang(), packGiven ?? readPackCached(accessToken, tenantId)]);
  // the business type (job CL): once per request (the frame asked already). Its own words (the helpers' names) go on top of the dictionary; a business type with a checklist of its own shows it instead of the first-run wizard
  // a business's own word for a visit (Site visit, Campus visit, Test drive ...) where the screens said "store" (C1 #308)
  const packT = pack ? withVisitWords(withPackT(withModuleT(appT(lang), pack, appDict(lang)), pack, lang), pack, lang) : appT(lang);
  // a school's Lead Finder finds organisations (C1, 5 Nov): its rows and its one upsell row say so (`key@organisations`), never retailers
  const finderAccessNow = await finderAsked;
  const finderAudience = finderAccessNow?.audience ?? "businesses";
  const t = withModuleT(packT, audienceModules(finderAudience), appDict(lang));
  const now = clock();
  let data, name, setup = null, sample = null, packCards: Awaited<ReturnType<typeof readPackCards>> = [];
  let chipKeys: readonly ChipKey[] | null = null;
  let newLeads: number | null = null;
  const base = `/app/tenants/${tenantId}`;
  const manages = role === "owner" || role === "admin";
  const ownSteps = manages && usesChecklist(pack);
  // FIRST_RUN_TYPE: a workspace made without a business type is asked once, on Get started, before anything else (the first steps then are the business's own, not a saree shop's)
  if (firstRunType() && manages && pack !== null && !usesChecklist(pack)) redirect(`${base}/start`);
  const tt: T = (key, vars) => t(key as "frame.notyet", vars);
  // does this business type have a lead template (the API's own list)? Only then does "Your team" show the Lead Desk workers (and are the leads read for it)
  // (job fast-taps: asked, not awaited here: design v6 never draws the Lead Desk team, so only the older look and the checklist steps below need the answer; the template list is also cached in the server, lib/lead-desk/source.ts)
  const deskPackAsked: Promise<boolean> = pack ? templatesAsked.then((list) => list.some((x) => x.packId === pack.packId)) : Promise.resolve(false);
  // TODAY_SUMMARY_SCREENS=1: the page body's reads are asked of the API in ONE request (lib/api/today-summary.ts): the default sections minus what this page will not draw for this role and these flags, plus the opt-in ones this business type's own cards and checklist need (`include=`, `checks=`). The readers below are answered from it.
  const leadSteps = ownSteps && pack ? await leadDeskSteps(pack, await deskPackAsked) : [];
  const checks = ownSteps && pack ? stepChecks(pack.modules, leadSteps) : [];
  primeTodaySummary(accessToken, tenantId, summarySkip({ role, finderOn: role !== "viewer" && finderAccessNow?.access === "on", outreachOn: outreachScreens() === "on", tasksOn: taskScreens() === "on", leadsOn: leadsScreens() === "on", v6: designV6() && role !== "viewer" }), { include: summaryInclude({ role, modules: pack?.modules ?? null, checks, outcomesOn: outcomeScreens() === "on" }), checks });
  // design system v6 (Owner, Admin, Sales): the page is drawn in parts as they are read, the briefing line and the first rows of Needs you without waiting for the slowest data (today-stream.tsx). The older looks wait for everything, as they always did.
  if (designV6() && role !== "viewer") {
    const finderState = finderAccessNow?.access ?? "hidden";
    // C1's small briefing read (asked at the top of this function): its answer, if it comes within 300 ms, sizes the placeholders of the parts that are still on the way (no layout shift when they arrive)
    const briefingNow = await timed("briefing_wait", () => Promise.race([briefing, new Promise<null>((r) => setTimeout(() => r(null), 300))]));
    mark("today_shell"); // (SERVER_TIMING=1 only) the page's box and its placeholders go out from here
    return streamedToday({ briefing, briefingNow, accessToken, userId, tenantId, role, shop, lang, pack, t, tt, base, now, hour: hourInIndia(new Date(now)), deskPack: deskPackAsked, finderState, chipKeys: todayChips({ finder: finderState === "on", files: assistantWorkScreens(tenantId) !== "off" }), example, kept, setupParam, liveParam, help: helpTipFor(lang, `/app/tenants/${tenantId}`, "today") });
  }
  const deskPack = await deskPackAsked;
  // These four do not wait for the page's data: they start NOW, with the big read below, and are awaited where they are drawn (Today made them one after another after it: staging, 12 Nov 2026, about four extra round trips before the first byte of the page).
  // A rejection that arrives while the page is still waiting for something else is not lost: the same promise is awaited below (and raises there).
  const totalsAsked = early(role === "viewer" ? Promise.resolve({ mode: "off" } as const) : readOutcomeTotals({ token: accessToken, tenantId }));
  const standupAsked = early(manages && aiTeamScreens() !== "off" ? standupToday(tenantId, lang) : Promise.resolve(null));
  const topupsAsked = early(manages ? topupsToday({ token: accessToken, tenantId, lang, owner: role === "owner" }) : Promise.resolve(null));
  const demoAsked = early(readIsDemo(accessToken, tenantId, shop));
  const offersAsked = early(readOffersWaiting(accessToken, tenantId, role, base)); // the Owner's "offers waiting for your approval" line (OFFER_SCREENS); nothing for anyone else
  const doorAsked = early(doorNote({ token: accessToken, tenantId, role, lang })); // the real-data door's one line (the Owner only, while the workspace takes only made-up test people)
  // the setup checklist's facts: started with the other reads, drawn under the cards AFTER the first paint (activation-intro.tsx); the steps the person put away from Today (a cookie of this browser) are not drawn, they stay in Settings
  const activationAsked = early(ownSteps && pack ? readActivation(accessToken, tenantId, pack, t, leadSteps).then(async (a) => withoutHidden(a, await readHidden(tenantId))).catch((): Activation | null => null) : Promise.resolve<Activation | null>(null));
  try {
    // the Owner of a workspace that is not set up yet sees the setup wizard / checklist (job BJ): its facts are read here, with existing endpoints only
    // what Lead Desk adds (hot leads, plans waiting, callbacks due, limits reached) joins "Needs you" in any workspace; its workers replace the shop's helpers only in a business type that has a lead template (the API's own list: no type is named here)
    let desk: Awaited<ReturnType<typeof readLeadDesk>>;
    let finder: Awaited<ReturnType<typeof readFinderNeeds>>;
    let counts: Awaited<ReturnType<typeof getNavCounts>> | null;
    [data, name, setup, sample, packCards, desk, finder, counts] = await Promise.all([
      readToday(accessToken, tenantId, role),
      readDisplayName(accessToken, tenantId, userId),
      role === "owner" && !usesChecklist(pack) && !designV6() ? readSetupFacts(accessToken, tenantId, shop) : Promise.resolve(null), // (the design system v6 has its own day-one checklist: the older wizard is not read)
      manages && pack ? getExampleStatus(accessToken, tenantId) : Promise.resolve(null),
      readPackCards({ accessToken, tenantId, role, pack, now, formatMoney: formatRupeesShort }),
      readLeadDesk({ token: accessToken, tenantId, userId }, role, base, tt, (tag) => sourceNameOf(tt, tag), now, deskPack),
      // the Lead Finder's businesses that need a person (only where the Lead Finder is available: the frame's answer, read once per request; one that cannot be told adds nothing)
      role === "viewer" ? Promise.resolve([]) : readFinderAccessCached(accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : null)).then((a) => readFinderNeeds({ token: accessToken, tenantId }, role, a?.access ?? null, base, tt)),
      // the menu's numbers (C1's nav-counts, cached 30 s by the API): Today's New leads card when the workspace has no Lead Desk; one that cannot be read is no card
      getNavCounts(accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : null)),
    ]);
    // the Lead Finder is named in "Your team" exactly where its own API says it is available and the plan has it (C1, 4 Nov): the helpers' status may still say "not built" for it
    const finderAccess = (await readFinderAccessCached(accessToken, tenantId).catch(() => null))?.access ?? "hidden";
    chipKeys = todayChips({ finder: finderAccess === "on" && role !== "viewer", files: assistantWorkScreens(tenantId) !== "off" && role !== "viewer", quotes: pack === null || hasModule(pack, "quotes") });
    // Lead Desk's items and workers, the Lead Finder's businesses, the menu's number and the plan's one upsell row join what the API said (ONE function, the one the page that draws in parts uses too)
    const composed = composeToday(data, { desk, finder, deskPack, counts, campus: packCards.some((c) => c.id === "campus"), finderState: finderAccess, role, base, tt, now });
    data = composed.data;
    newLeads = composed.newLeads;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  // the decisions on the cards: server actions bound to this workspace (the browser never holds the token)
  const actions: TodayActions = todayActionsFor(tenantId, role);
  // today's totals of what happened after the calls and follow-ups (job DM): drawn only when the flag is on (OUTCOME_SCREENS); a role that is not Owner, Admin or Sales does not see them
  const totals = await totalsAsked;
  // totals that cannot be read are not drawn (owner's review, 5 Nov: Today never says "Not available yet")
  const outcomes = totals.mode === "ok" ? <OutcomesToday words={wordsFor(lang, ["outcome.today."], ["frame.notyet"])} totals={totals.data} /> : null;
  // "Live now" (job DM): a call that is going on. There is no telephony yet, so only the pretend call of CALL_SCREENS=mock is ever shown; nothing is drawn with the flag off
  const live = callScreens() === "mock" && role !== "viewer" ? <LiveNowCard words={wordsFor(lang, ["call.now."])} callee={MOCK_CALL.callee} info={`${t(`call.kind.${MOCK_CALL.kind}` as "call.kind.followup")} · ${LANGUAGE_NAMES[MOCK_CALL.lang].native}`} href={`/app/tenants/${tenantId}/office/live`} /> : null;
  // the daily stand-up (job ai-team-v2): Owner and Admin, with My AI team v2 on; one that cannot be read is simply not drawn
  // the design system v6 (DESIGN_V6) has its own band for Owner, Admin and Sales and is drawn in parts (today-stream.tsx, above); the older looks, and a Viewer (who has no assistant to command), get Today as it was
  const v6: V6In | null = null;
  const [standup, topups, demo, offersWaiting, door] = await Promise.all([standupAsked, topupsAsked, demoAsked, offersAsked, doorAsked]);
  const offers = offersWaiting ? { line: offersWaiting.count === 1 ? t("today.offers.one") : t("today.offers.other", { n: offersWaiting.count }), open: t("today.offers.open"), href: offersWaiting.href } : null;
  // app v4 (APP_V4): the hero above the composer (part 2), from the real data read above (the design system v6 has its own band instead)
  const hero = appV4() && !v6 ? await todayHero({ token: accessToken, tenantId, lang, data, totals, role }) : null;
  const plan = appV4() && !v6 ? planOrReport({ tenantId, lang, data, hour: hourInIndia(), standup: manages && aiTeamScreens() !== "off" }) : null;
  // the "example data" banner (blueprint 3.2) is the first-run offer of a workspace made with a chosen business type; a workspace that existed before business types sees it only while a sample is loaded (so it can be removed)
  const showSample = sample !== null && (sample.loaded || (usesChecklist(pack) && pack?.hasExampleData !== false));
  const notice: ExampleNotice = example === "loaded" || example === "removed" || example === "reset" || example === "unavailable" || example === "failed" ? example : null;
  // the example-data notice is ONE slim line under the greeting; "Finish setting up" comes under the cards (owner review, 1 Nov): what needs the person is the first thing on Today, whatever the workspace's age
  const exampleLine = showSample && sample ? <ExampleBanner state={sample.loaded ? "loaded" : "available"} notice={notice} kept={kept} load={loadExampleAction.bind(null, tenantId)} remove={removeExampleAction.bind(null, tenantId)} reset={resetExampleAction.bind(null, tenantId)} t={t} /> : null;
  const intro = ownSteps && pack ? <ActivationIntro asked={activationAsked} base={`/app/tenants/${tenantId}`} t={t} hide={setStepHiddenAction.bind(null, tenantId)} /> : null;
  const view = (
      <TodayView v6={v6} v5={appV4() && todayV5()} hero={hero} plan={plan} chipKeys={chipKeys} demo={demo} exampleLine={exampleLine} intro={intro} live={live || standup ? <>{live}{standup}</> : null} outcomes={outcomes} packCards={packCards} newLeads={newLeads} hasOrders={!pack || pack.modules.includes("orders")} help={helpTipFor(lang, `/app/tenants/${tenantId}`, "today")} offers={offers} data={data} name={name} hour={hourInIndia(new Date(now))} now={now} base={`/app/tenants/${tenantId}`} t={(key, vars) => t(key as "frame.notyet", vars)} lang={lang} role={role} actions={actions} outboxHref={role === "viewer" ? null : `/app/tenants/${tenantId}/outbox?tab=sent`} />
  );
  const setupActions: SetupActions = { saveHours: saveHoursAction.bind(null, tenantId), saveItem: saveItemAction.bind(null, tenantId) };
  return (
    <main className={v6 ? pageMainToday : pageMain} lang={lang}>
      {topups}
      {door}
      {setup && !v6 ? (
        <SetupGate tenantId={tenantId} base={`/app/tenants/${tenantId}`} lang={lang} facts={setup} words={setupWords(lang)} actions={setupActions} slim={appV4()}>
          {view}
        </SetupGate>
      ) : (
        view
      )}
    </main>
  );
}
