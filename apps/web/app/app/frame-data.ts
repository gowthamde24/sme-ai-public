import { cache } from "react";

import type { FrameData } from "@/components/v2/app/contract";
import { ApiRequestError } from "@/lib/api/client";
import { getPlan } from "@/lib/api/plan";
import { getAiUsage } from "@/lib/api/ai-usage";
import { getWorkspaceProfile } from "@/lib/api/workspace";
import { readAvailability } from "@/lib/api/lead-finder";
import { audienceModules, audienceOf, finderAccess, type Audience, type Availability, type FinderAccess } from "@/lib/lead-finder/types";
import { appDict } from "@/i18n/app";
import { LANGS, type Lang } from "@/i18n/lang";
import { withModuleWords } from "@/lib/packs/module-words";
import { readEntitlements } from "@/lib/plan/tier-source";
import { LEAD_DESK, type Entitlements } from "@/lib/plan/tier";
import { readPackCached } from "@/lib/packs/read";
import { packFrame } from "@/lib/packs/resolve";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { readBalance } from "@/lib/balance/source";
import { activityScreens, appV4, connectV2Screens, designV6, earlyAccess, settingsOpen } from "@/lib/screens/flag";

import { readTodayCached } from "./tenants/[tenantId]/today-read";

/**
 * The plan and the AI usage once per request (job CH): the frame (this file) and the Settings page both show them, and one page load should ask the API once. Outside a request (tests, client code) `cache` does not remember,
 * so every call asks, as before.
 */
export const readPlanCached = cache((accessToken: string, tenantId: string) => getPlan(accessToken, tenantId));
/** The business profile (its logo) once per request: the menu draws the logo; any member may read it. */
export const readProfileCached = cache((accessToken: string, tenantId: string) => getWorkspaceProfile(accessToken, tenantId));
export const readUsageCached = cache((accessToken: string, tenantId: string) => getAiUsage(accessToken, tenantId));
/** Whether the Lead Finder is here at all (`GET /lead-finder/availability`), once per request: the frame, Today and Settings all ask. Null = cannot tell (hidden). */
export const readFinderCached = cache((accessToken: string, tenantId: string) => readAvailability(accessToken, tenantId));
/** The workspace's plan tier (AI Workforce or Lead Desk, lib/plan/tier-source.ts), once per request. Never fails except for a rejected session: a tier that cannot be told is AI Workforce. */
export const readEntitlementsCached = cache((accessToken: string, tenantId: string) => readEntitlements(accessToken, tenantId));
/**
 * What the screens do with the Lead Finder (`on`, `upsell` or `hidden`: lib/lead-finder/types.ts `finderAccess`), from its availability and the plan tier, once per request: the frame, Today, the Prospects tab, Settings and the
 * chat all ask. `audience`: whose words its screens speak (a school's are organisations: `audienceOf`). Only a rejected session is thrown.
 */
export const readFinderAccessCached = cache(async (accessToken: string, tenantId: string): Promise<{ access: FinderAccess; availability: Availability | null; plan: Entitlements; audience: Audience }> => {
  const [availability, plan, pack] = await Promise.all([readFinderCached(accessToken, tenantId), readEntitlementsCached(accessToken, tenantId), readPackCached(accessToken, tenantId).catch(() => null)]);
  // the Lead Finder's own `not_in_plan` (C1's #317) means the plan is Lead Desk even where the tier is not read (the flag is off): the badge and the card agree
  return { access: finderAccess(availability), availability, plan: availability?.reason === "not_in_plan" && plan.features.leadFinder ? LEAD_DESK : plan, audience: audienceOf(availability, pack?.modules) };
});

/**
 * What the frame shows besides the menu, for ONE workspace: the plan under the business name (`getPlan`), the AI usage card (`getAiUsage`) and the count on Today
 * (`getToday().cards.waiting`). Each is read on its own, so one that fails is null (the frame says "Not available yet" in that one place only). The API gives the AI usage to
 * Owner and Admin only: for anyone else its 403 means the card is not drawn at all (not "Not available yet": there is nothing to wait for). Never throws.
 */
export async function readFrameData(accessToken: string, tenantId: string, lang = "en"): Promise<FrameData> {
  // design system v6: the rupee balance and the assistant's state need nothing of the six reads below, so they are asked WITH them (they were asked after the slowest of the six had answered: one more round trip in every workspace layout; C2, 19 Nov 2026). Both
  // readers turn a failure into null, so a rejection here (a cookie that cannot be read) is only held back until the answer below.
  const extrasAsked = designV6() ? Promise.all([readBalance(accessToken, tenantId), readAssistantStatus(accessToken, tenantId)]) : null;
  void extrasAsked?.catch(() => undefined);
  const [plan, usage, today, pack, profile, finder] = await Promise.allSettled([readPlanCached(accessToken, tenantId), readUsageCached(accessToken, tenantId), readTodayCached(accessToken, tenantId), readPackCached(accessToken, tenantId), readProfileCached(accessToken, tenantId), readFinderAccessCached(accessToken, tenantId)]);
  // the Lead Finder (its Prospects tab) only where the API says it is available, or where only the plan keeps it away (Lead Desk: the tab opens the "part of AI Workforce" card); a business type without it, a switched-off one
  // or one that cannot be told is hidden like a module the business type does not have
  const finderOn = finder.status === "fulfilled" && finder.value.access !== "hidden";
  const packed = pack.status === "fulfilled" && pack.value ? packFrame(pack.value, lang) : null;
  // the API decides where the Lead Finder is (a school gets it on AI Workforce, C1 5 Nov: its pack does not list the module), and an organisations Lead Finder's tab says "Find organisations", never "retailers" or the pack's own word
  const withFinder = packed && finderOn && finder.status === "fulfilled" ? withFinderTab(packed, finder.value.audience, lang) : packed;
  // CONNECT_V2_SCREENS: the first tab of the Connectors row is the ONE page "Connect your tools" (the word comes with the pack's labels, not in the frame's own dictionary: that stays small)
  const frame = withFinder && connectV2Screens() ? withConnectTab(withFinder, lang) : withFinder;
  // design system v6: the rupee balance for the business card (null where it is not known; never "credits")
  const [balance, assistant] = extrasAsked ? await extrasAsked : [null, null];
  return {
    plan: plan.status === "fulfilled" ? plan.value : null,
    usage: usage.status === "fulfilled" ? usage.value : null,
    showUsage: !(usage.status === "rejected" && usage.reason instanceof ApiRequestError && usage.reason.status === 403),
    waiting: today.status === "fulfilled" ? today.value.cards.waiting : null,
    ready: true,
    live: activityScreens() !== "off",
    logoUrl: profile.status === "fulfilled" ? profile.value.logoUrl : null,
    pack: frame && !finderOn && frame.modules.includes("lead_finder") ? { ...frame, modules: frame.modules.filter((m) => m !== "lead_finder") } : frame,
    v4: appV4(),
    ...(earlyAccess() ? { earlyAccess: true } : {}),
    ...(settingsOpen() ? { settingsOpen: true } : {}),
    ...(connectV2Screens() ? { connect: true } : {}),
    ...(designV6() ? { ds: true, balance: balance ? { text: balance.text, low: balance.low, minutes: balance.minutesEstimate } : null, assistant: assistant ? assistant.state : null } : {}),
  };
}

/** The frame with the first tab of the Connectors row named "Connect your tools" (the new page) instead of "Where leads come from". */
function withConnectTab<F extends { labels: Readonly<Record<string, string>> }>(frame: F, lang: string): F {
  const dict = appDict((LANGS as readonly string[]).includes(lang) ? (lang as Lang) : "en") as Record<string, string>;
  return { ...frame, labels: { ...frame.labels, "nav.item.lead-sources": dict["cx.title"] ?? "Connect your tools" } };
}

/** The frame with the Lead Finder's tab: its module on (the API said it is here), and the tab's own word whatever the pack calls it: "Find customers", and "Find organisations" for an organisations Lead Finder (`nav.item.retailers@organisations`). */
function withFinderTab<F extends { modules: readonly string[]; labels: Readonly<Record<string, string>> }>(frame: F, audience: Audience, lang: string): F {
  const modules = frame.modules.includes("lead_finder") ? frame.modules : [...frame.modules, "lead_finder"];
  const dict = appDict((LANGS as readonly string[]).includes(lang) ? (lang as Lang) : "en") as Record<string, string>;
  const word = withModuleWords({ "nav.item.retailers": dict["nav.finder.customers"], "nav.item.retailers@organisations": dict["nav.item.retailers@organisations"] }, audienceModules(audience))["nav.item.retailers"];
  return { ...frame, modules, labels: { ...frame.labels, "nav.item.retailers": word } };
}
