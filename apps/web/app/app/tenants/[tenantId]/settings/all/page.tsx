import { SupportAccessCard } from "@/components/v2/app/privacy/SupportAccessCard";
import { readSupportAccess, readVisitRequests, type VisitRequest } from "@/lib/api/support-access";
import { approveVisitAction, decideVisitRequestAction, setRequireOkAction } from "../support-access-actions";
import { QuotePolicySection } from "../../quote-policy/quote-policy-section";
import { secondFactorNeeded } from "@/lib/auth/second-factor";
import { ShieldCheck } from "lucide-react";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { cookies } from "next/headers";

import { LangSelect } from "@/components/v2/controls/LangSelect";
import { ThemeChoice, type ThemePick } from "@/components/v2/controls/ThemeChoice";
import { UsageCard, planText } from "@/components/v2/app/frame-parts";
import type { PlanWallet } from "@/components/v2/app/contract";
import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { menuTitle } from "../../menu-title";
import { ApiDownV2, PageTop, Pill, SectionTabs } from "@/components/v2/app/parts";
import { cardBox } from "@/components/v2/app/Card";
import { SettingsSections } from "@/components/v2/app/settings/LazySettingsSections";
import { breakAll, btnQuiet, link, listPlain, memberRow, youMark, mutedText, pageH2, pageMain, surface as boxedSurface } from "@/components/v2/app/ui";
import { appT, frameLabels } from "@/i18n/app";
import { authT } from "@/i18n/auth";
import { getLang } from "@/i18n/get-lang";
import { THEME_COOKIE, readTheme } from "@/i18n/preferences";
import { SchedulerCard, SystemSwitchCard } from "@/components/v2/app/agent-settings/AgentStatusCards";
import { AutomationSimple, BusinessTypeCard, GstinForm, MyProfile, NotificationsSettings, QuietHoursForm, RemindersForm, SendingForm } from "@/components/v2/app/settings/LazyTabs";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { getOutboxSettings, type OutboxSettings } from "@/lib/api/outbox";
import { getSchedulerSettings, getSchedulerStatus, type SchedulerSettings, type SchedulerStatus } from "@/lib/api/scheduler";
import { isCanonicalUuid } from "@/lib/api/crm";
import { fetchMembers, type Member } from "@/lib/api/orders";
import { type Plan } from "@/lib/api/plan";
import { type AiUsage } from "@/lib/api/ai-usage";
import { requireUser } from "@/lib/auth/session";

import { planWallet, readBalanceCached, readFinderAccessCached, readPlanCached, readUsageCached } from "../../../../frame-data";
import { TierCard } from "@/components/v2/app/plan/TierCard";
import type { Included } from "@/lib/plan/tier";
import { audienceModules } from "@/lib/lead-finder/types";
import { FinderSettingsForm } from "@/components/v2/app/prospects/LazyFinderSettingsForm";
import { getFinderSettings } from "@/lib/api/lead-finder";
import type { FinderSettings } from "@/lib/lead-finder/types";
import { saveFinderSettingsAction } from ".././lead-finder-actions";
import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { DataSection } from "@/components/v2/app/data/DataSection";
import { getBusinessProfile } from "@/lib/api/gstin";
import { PrivacySection } from "@/components/v2/app/privacy/PrivacySection";
import { readConsentList } from "@/lib/api/consent-list";
import { listMyDeletions, listMyExports, listWorkspaceDeletions } from "@/lib/api/privacy";
import { getCalendarFeed, getExportFormats, listImportJobs, type CalendarFeed, type ExportFormat, type ImportJob } from "@/lib/api/data";
import { settle, type Part } from "@/lib/api/part";

import { FieldsSection } from "@/components/v2/app/fields/FieldsSection";
import { readPackCached } from "@/lib/packs/read";
import { exampleFor, examplesFor } from "@/lib/examples/examples";
import { withModuleWords } from "@/lib/packs/module-words";
import { listCustomFields } from "@/lib/api/custom-fields";
import { usesChecklist } from "@/lib/packs/activation";
import type { FieldEntity, WorkspaceField } from "@/lib/packs/types";

import { addFieldAction, setFieldActiveAction, updateFieldAction } from ".././field-actions";
import { saveQuietHoursAction, saveRemindersAction, saveSendingAction } from ".././agent-settings-actions";
import { makeCalendarFeedAction, revokeCalendarFeedAction } from ".././data-actions";
import { saveShopGstinAction } from ".././gstin-actions";
import { cancelAccountDeletionAction, cancelWorkspaceDeletionAction, executeWorkspaceDeletionAction, exportLinkAction, getExportAction, requestAccountDeletionAction, requestExportAction, requestWorkspaceDeletionAction } from ".././privacy-actions";
import { agentWords } from ".././agent-words";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { BRAND_NAME } from "@/design/brand";
import { ADDRESSES } from "@/lib/site/business";
import { PlanSection } from "@/components/v2/app/plan/PlanSection";
import { AssistantSettings } from "@/components/v2/app/assistant/LazyAssistantSettings";
import { CallSettingsAdvanced } from "@/components/v2/app/assistant/LazyCallSettingsAdvanced";
import { OwnVoice } from "@/components/v2/app/assistant/LazyOwnVoice";
import { assistantProfile } from "@/lib/assistant/defaults";
import { readAssistant, readAssistantName, readAssistantNameForEdit } from "@/lib/assistant/source";
import { CALL_LANG_NAMES, CALL_LANGS, type CallLang } from "@/lib/assistant/types";
import { readCallSettings } from "@/lib/call-settings/source";
import { readOwnVoice } from "@/lib/own-voice/source";
import { aboutBusinessScreens, assistantScreens, autoReplyScreens, callScreens, callSettingsScreens, dpdpScreens, hungUpAutoCall, leadsScreens, openingLineScreens, ownVoiceScreens, pronunciationScreens, talkTrainingScreens, topupScreens, voicePickerScreens, voiceSampleScreens, planTierScreens, settingsOpen, supportAccessScreens } from "@/lib/screens/flag";
import { previewAllowed } from "@/lib/screens/preview";
import { AboutBusiness } from "@/components/v2/app/assistant/LazyAboutBusiness";
import { enhanceAction } from ".././enhance-actions";
import { ReplyPriceForOwner } from "@/components/v2/app/billing/ReplyPriceForOwner";
import { readReplyPrice } from "@/lib/api/reply-price";
import { AutoReply } from "@/components/v2/app/assistant/LazyAutoReply";
import { ReturnCallSwitch } from "@/components/v2/app/assistant/LazyReturnCallSwitch";
import { Pronunciation } from "@/components/v2/app/assistant/LazyPronunciation";
import { PanelTabs } from "@/components/v2/app/assistant/PanelTabs";
import { readPronunciation } from "@/lib/pronunciation/source";
import { readAutoReply } from "@/lib/auto-reply/source";
import { readReturnCall } from "@/lib/return-call/source";
import { setAutoReplyAction } from "../../auto-reply-actions";
import { setReturnCallAction } from "../../return-call-actions";
import { apiFor } from "@/lib/context/server";
import { VoicePicker } from "@/components/v2/app/assistant/LazyVoicePicker";
import { readVoicePicker } from "@/lib/voice-picker/source";
import { inForce, pickerOrder, type PickerLang } from "@/lib/voice-picker/types";
import { withNamedAssistant } from "@/lib/assistant/default-name";
import { DEFAULT_ASSISTANT_NAME } from "@/lib/assistant/name";
import { chooseVoiceAction, chooseVoiceGenderAction } from "../../voice-picker-actions";
import { readOpeningLine } from "@/lib/opening-line/source";
import { readConsents } from "@/lib/dpdp/source";
import { RESPONSE_DAYS } from "@/lib/site/business";
import { grievanceAction, setMarketingAction } from "../../dpdp-actions";
import { renameAssistantAction, saveAssistantAction, testCallAction } from "../../assistant-actions";
import { saveCallSettingsAction } from "../../call-settings-actions";
import { deleteVoiceAction, sentenceAction } from "../../own-voice-actions";
import { FAKE_CHECKOUT, planScreens } from "@/lib/plan/flag";
import { readDayOneActivation } from "@/lib/packs/day-one-activation";
import { CATALOGUE, planById } from "@/lib/plan/catalogue";
import { readCatalogue, readWorkspacePlan } from "@/lib/plan/source";
import { cancelPlanAction, endPlanTrialAction, fixPlanPaymentAction, startPlanAction } from "../../plan-actions";
import { topupsPart } from ".././topups-part";
import { BusinessForm, BusinessLogo } from "@/components/v2/app/settings/BusinessForm";
import { getWorkspaceProfile, type WorkspaceProfile } from "@/lib/api/workspace";
import { readTypeList } from "@/lib/packs/type-list";
import { BUSINESS_LANGUAGES, getProfile, PROFILE_LANGUAGES, type BusinessProfile } from "@/lib/api/profile";
import { logoAction, saveBusinessAction } from ".././business-actions";
import { ActivationCard } from "@/components/v2/app/start/ActivationCard";
import { readActivation, type Activation } from "@/lib/packs/activation";
import { leadDeskSteps } from "@/lib/packs/lead-activation";
import { readHidden } from "@/lib/packs/hidden-steps";
import { setStepHiddenAction } from "../../start-hide-actions";
import { pictureAction, saveMyProfileAction } from ".././profile-actions";
import { Avatar } from "@/components/v2/app/Avatar";
import { lettersOf } from "@/components/v2/app/letters";
import { getMyProfile, getPeople, type MyProfile as MyProfileData, type Person } from "@/lib/api/me";
import { signOutEverywhereAction } from "../../../../actions";
import { AssistantActivity } from "@/components/v2/app/settings/LazyAssistantActivity";
import { readActivity } from "@/lib/assistant-work/source";
import { appV4, assistantWorkScreens, designV6, earlyAccess, jobsScreens, moreLanguages, sentenceForms } from "@/lib/screens/flag";
import { signOut } from "@/app/app/actions";
import { setPackAction } from "../../start/actions";
import { listPacks } from "@/lib/api/pack";
import { typeKeywords } from "@/lib/packs/type-search";
import { SettingsV6 } from "@/components/v2/app/settings/SettingsV6";
import { BusinessSimple, LanguageSimple, NotificationsSimple } from "@/components/v2/app/settings/simple/Lazy";
import { readSettingsV6 } from ".././settings-v6-data";
import { createKeyAction, revokeKeyAction, rotateKeyAction } from ".././developer-actions";
import { offeredLangs } from "@/lib/languages";
import { shownWithSaved } from "@/lib/launch-langs";
import { LimitsView } from "@/components/v2/app/limits/LimitsView";
import { readLimits, readLimitsRaw } from "@/lib/limits/source";
import { LimitsControls } from "@/components/v2/app/limits/LazyLimitsControls";
import { putLimitsAction } from "../../limits-actions";
import { quietButton } from "@/components/v2/quiet-button";

export const metadata = { title: `Settings · ${BRAND_NAME}` };
// Per-user data from the API: never statically rendered or cached.
export const dynamic = "force-dynamic";

const SECTIONS = ["business", "profile", "plan", "members", "quotes", "fields", "data", "language", "assistant", "activity", "agent", "leadfinder", "notifications", "limits", "security", "privacy"] as const; // plan-id-ok: "business" is the Business settings tab, not the Business plan
type Section = (typeof SECTIONS)[number];
/** The moment the page is drawn (ms), read once. */
const clock = (): number => Date.now();
/** A read that failed is null (the card says "Not available yet"); a rejected session is thrown so the page can send the person to sign in. */
function rethrowAuth(error: unknown): null {
  if (error instanceof ApiAuthError) throw error;
  return null;
}
function UnreadCard({ note }: { note: string }) {
  return (
    <section className={surface}>
      <p className="text-sm text-muted">{note}</p>
    </section>
  );
}
const pick = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

/** A section of a Settings part is one Card (owner, 26 Nov 2026: no loose sections), with its heading inside; SETTINGS_OPEN keeps the plain fields inside it. */
const surface = settingsOpen() ? cardBox : boxedSurface;

/**
 * /app/tenants/[tenantId]/settings, one part at a time (?section=): the business and its plan, the members (a list: nobody is added here), the language and the look, the security of the
 * person's sign-in, and privacy (the way to the erasure and suppression pages). The plan and the AI usage come from getPlan() / getAiUsage() of lib/api (Job AD); one that cannot be read says "Not available yet", and the
 * AI usage is shown to Owner and Admin only (the API refuses the others). The security and privacy words stay English until a person reviews them.
 */
/** the card pages that open one form here ("Change" / "Open"): the way back goes to /settings/<from> */
const FOCUS_FROM = ["business", "account", "calls", "assistant"] as const;

export default async function SettingsPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/settings/all">) {
  const user = await requireUser();
  const { tenantId } = await params;
  const query = await searchParams;
  if (!isCanonicalUuid(tenantId)) notFound();
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  const lang = await getLang();
  const t = appT(lang);
  const labels = frameLabels(lang);
  const wanted = pick(query.section);
  const base = `/app/tenants/${tenantId}`;
  const words = agentWords(lang);
  const admin = tenant.role === "owner" || tenant.role === "admin";
  // design system v6 (owner 13 Nov 2026): the menu's Settings opens plain cards (Business, Team, Connections, Notifications, Language and theme, Privacy and data, Developer API keys); every old tab stays at ?section=... (the Edit buttons open them)
  if (designV6() && wanted === undefined) {
    let theme6: ThemePick = "system";
    try {
      theme6 = readTheme((await cookies()).get(THEME_COOKIE)?.value) ?? "system";
    } catch {
      /* outside a request: follow the system */
    }
    // Settings > Business type (Owner only): the current type and the same search box as the first-run page; a change asks first and uses the existing PUT /pack
    const typePack = tenant.role === "owner" ? await readPackCached(user.accessToken, tenantId) : null;
    const typeList = typePack ? await listPacks().catch(() => []) : [];
    // the owner's own words when the type is Other (shown instead of just "Other")
    const typeLabel = typePack?.packId === "other" ? (await getWorkspaceProfile(user.accessToken, tenantId).catch(() => null))?.typeLabel ?? null : null;
    const businessTypeNode =
      typePack && typeList.length > 0 ? (
        <BusinessTypeCard
          currentLabel={typeLabel}
          words={wordsFor(lang, ["bt.", "start.type."])}
          current={{ id: typePack.packId, name: typePack.names[lang] ?? typePack.names.en }}
          choices={typeList.map((p) => ({ id: p.packId, name: p.names[lang] ?? p.names.en, line: p.summary[lang] ?? p.summary.en ?? "", keywords: typeKeywords(p) }))}
          save={setPackAction.bind(null, tenantId)}
        />
      ) : null;
    return (
      <>
      <SettingsV6
        businessExamples={admin ? examplesFor(typePack?.packId ?? (await readPackCached(user.accessToken, tenantId).catch(() => null))?.packId, ["shop_name", "town", "address"], lang) : {}}
        businessType={businessTypeNode}
        signOut={signOut}
        email={user.email}
        words={wordsFor(lang, ["sv6.", "bt.title", "settings.biz.", "settings.language.", "set.f.", "team.role.", ...(jobsScreens() !== "off" ? ["jobs.dnc.", "jobs.set.", "nset."] : [])], ["pc.err.read_only", "today.act.edit", "today.act.cancel", "catalogue.v6.publish", "settings.biz.name", "settings.biz.town", "settings.biz.phone", "settings.language.language", "settings.language.appearance", "settings.theme.system", "settings.theme.light", "settings.theme.dark", "wa.state.connected", "wa.state.connecting", "wa.state.needs_attention", "wa.state.not_connected", "phv6.state.not_set_up", "phv6.state.kyc_pending", "phv6.state.active", "phv6.state.getting_ready", "phv6.state.calls_off", "phv6.state.checking", "jobs.set.b.con.sources.paused", "apierr.generic"])}
        lang={lang}
        base={base}
        title={await menuTitle("settings", lang, user.accessToken, tenantId)}
        help={helpTipFor(lang, base, "settings", true)}
        admin={admin}
        owner={tenant.role === "owner"}
        assistant={admin && assistantScreens() === "on" ? await readAssistantNameForEdit({ token: user.accessToken, tenantId }).then((got) => ({ name: got?.name ?? null, unread: got === null, rename: renameAssistantAction.bind(null, tenantId) })) : null}
        data={await readSettingsV6(user.accessToken, tenantId, admin)}
        tenantName={tenant.name}
        theme={theme6}
        langLabel={authT(lang)("lang.label")}
        notificationsHref={appV4() ? `${base}/settings?section=notifications` : null}
        save={saveBusinessAction.bind(null, tenantId)}
        dncHref={jobsScreens() !== "off" ? `${base}/do-not-call` : null}
        simple={jobsScreens() !== "off"}
        jobs={jobsScreens() !== "off"}
        developerActions={{ create: createKeyAction.bind(null, tenantId), rotate: rotateKeyAction.bind(null, tenantId), revoke: revokeKeyAction.bind(null, tenantId) }}
      />
      {previewAllowed() ? (
        <p className="mx-auto mb-8 mt-2 max-w-3xl px-4" data-part="preview-link">
          <Link href="/app/preview" className={btnQuiet}>
            {t("preview.title")}
          </Link>
        </p>
      ) : null}
      </>
    );
  }
  // the extra fields of the business type (job CL): a part of Settings for the people who run the business, only when the business has customers or a catalogue to put them on
  const pack = await readPackCached(user.accessToken, tenantId);
  const fieldEntities = pack ? (([pack.modules.includes("contacts") ? "contact" : null, pack.modules.includes("catalogue") ? "catalogue_item" : null].filter(Boolean)) as FieldEntity[]) : [];
  const fieldList: WorkspaceField[] | null = admin && fieldEntities.length > 0 ? await listCustomFields(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  // a workspace that existed before business types and has no field of its own keeps the Settings it always had; one made with a chosen business type, or that has fields, gets the tab
  // the business name, city and languages are editable by the people who run the business (read here; a failed read leaves the plain name)
  const onBusiness = wanted === undefined || wanted === "business";
  const workspace: WorkspaceProfile | null = admin && (onBusiness || (jobsScreens() !== "off" && wanted === "language")) ? await getWorkspaceProfile(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const businessProfile: BusinessProfile | null = workspace ? { name: workspace.name, town: workspace.city, languages: workspace.languages.filter((l) => (BUSINESS_LANGUAGES as readonly string[]).includes(l)), setupComplete: true } : admin && onBusiness ? await getProfile(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const typeList = workspace && tenant.role === "owner" ? await readTypeList(lang) : null;
  // the steps still to do of "Finish setting up", all of them (the ones put away from Today are marked, with the way back)
  const finish: Activation | null = admin && onBusiness && pack && usesChecklist(pack) ? await (designV6() ? readDayOneActivation({ token: user.accessToken, tenantId, shop: workspace?.name ?? businessProfile?.name ?? tenant.name, modules: pack.modules, base, t }).then((a) => a ?? readActivation(user.accessToken, tenantId, pack, t, [])) : readActivation(user.accessToken, tenantId, pack, t, await leadDeskSteps(pack))).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const putAway = finish ? await readHidden(tenantId) : [];
  const hasFields = admin && fieldEntities.length > 0 && (usesChecklist(pack) || (fieldList !== null && fieldList.length > 0));
  // the Plan part (job DK): only while the feature flag is on, and only for the people who run the business
  // Settings > Lead Finder (job lead-finder part D): for the Owner and Admin, only where the Lead Finder is here and in the plan (a business type without it, switched off, cannot be told or a Lead Desk plan: hidden)
  const finder = admin ? await readFinderAccessCached(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  // (owner decision 4 Nov; C1's #317) the plan tier's badge and "What's included": while PLAN_TIER_SCREENS is on, or where the Lead Finder says it is not in the plan (its upgrade card links here)
  const showTier = planTierScreens() !== "off" || finder?.access === "upsell";
  const hasPlan = admin && (planScreens() !== "off" || topupScreens() !== "off" || showTier);
  // Settings > AI assistant (job DM): only while its flag is on, and only for the Owner (the people who run the business may be admins, but the assistant is the Owner's to set up)
  const hasAssistant = tenant.role === "owner" && (assistantScreens() !== "off" || ownVoiceScreens() !== "off" || callSettingsScreens() !== "off" || openingLineScreens() !== "off" || voicePickerScreens() !== "off" || aboutBusinessScreens() !== "off" || autoReplyScreens() !== "off" || pronunciationScreens() !== "off" || talkTrainingScreens() || hungUpAutoCall());
  // Settings > Activity (the assistant does the work, ASSISTANT_WORK_SCREENS): what the assistant changed on request, for the people who run the business
  const workMode = assistantWorkScreens(tenantId);
  const hasActivity = admin && workMode !== "off";
  const hasLeadFinder = admin && finder?.access === "on";
  const section: Section = (SECTIONS as readonly string[]).includes(wanted ?? "") && !(wanted === "activity" && !hasActivity) && !(wanted === "agent" && tenant.role !== "owner") && !(wanted === "leadfinder" && !hasLeadFinder) && !(wanted === "fields" && !hasFields) && !(wanted === "plan" && !hasPlan) && !(wanted === "assistant" && !hasAssistant) && !(wanted === "notifications" && !appV4()) && !(wanted === "limits" && !(appV4() && admin)) && !(wanted === "quotes" && !admin) ? (wanted as Section) : "business"; // plan-id-ok: "business" is the Business settings tab, not the Business plan

  const finderSettings: FinderSettings | null = section === "leadfinder" ? await getFinderSettings(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  let members: Member[] | null = null;
  let people: Person[] = [];
  if (section === "members") {
    try {
      members = await fetchMembers(user.accessToken, tenantId);
      people = await getPeople(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : []));
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
    }
  }
  // Settings > My profile: the person's own name, language and picture (any member)
  // a failed read says so (with "Try again"), never "Not available yet": My profile is personal and open to every member on every plan
  let mine: Part<MyProfileData> | null = null;
  if (section === "profile") mine = await settle(() => getMyProfile(user.accessToken, tenantId)).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : Promise.reject(e)));
  let plan: Plan | null = null;
  let usage: AiUsage | null = null;
  let profile: Part<Awaited<ReturnType<typeof getBusinessProfile>>> | null = null;
  // the wallet says "Free start" or "Pay per use" under Plan, as the menu's business card does (the same read of this request; null = not known)
  let wallet: PlanWallet | null = null;
  if (section === "business") {
    try {
      [plan, usage, profile, wallet] = await Promise.all([readPlanCached(user.accessToken, tenantId).catch(rethrowAuth), admin && !hasPlan ? readUsageCached(user.accessToken, tenantId).catch(rethrowAuth) : null, settle(() => getBusinessProfile(user.accessToken, tenantId)), readBalanceCached(user.accessToken, tenantId).then((b) => planWallet(b, lang))]);
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      escalate(error);
      throw error;
    }
  }
  // Agent OWL (the Owner only): the sending switches, the reminders and the scheduler's status. Each read stands on its own; one that fails says "Not available yet" in its place.
  let sending: OutboxSettings | null = null;
  let reminders: SchedulerSettings | null = null;
  let scheduler: SchedulerStatus | null = null;
  if (section === "agent") {
    try {
      [sending, reminders, scheduler] = await Promise.all([getOutboxSettings(user.accessToken, tenantId).catch(rethrowAuth), getSchedulerSettings(user.accessToken, tenantId).catch(rethrowAuth), getSchedulerStatus(user.accessToken, tenantId).catch(rethrowAuth)]);
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      escalate(error);
      throw error;
    }
  }
  // Data (job CC): the calendar address is every member's; the import jobs and the export's file types are the Owner's and Admin's. Each read stands alone.
  let dataParts: { formats: Part<ExportFormat[]> | null; jobs: Part<ImportJob[]> | null; feed: Part<CalendarFeed> } | null = null;
  if (section === "data") {
    try {
      const [formats, jobs, feed] = await Promise.all([admin ? settle(() => getExportFormats(user.accessToken, tenantId)) : null, admin ? settle(() => listImportJobs(user.accessToken, tenantId)) : null, settle(() => getCalendarFeed(user.accessToken, tenantId))]);
      dataParts = { formats, jobs, feed };
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      escalate(error);
      throw error;
    }
  }
  // Privacy (job CC): my exports and deletions, the workspace's deletion (the Owner's) and the consent list, each read on its own.
  let dpdp: { consents: Awaited<ReturnType<typeof readConsents>> } | null = null;
  let privacy: { exports: Part<Awaited<ReturnType<typeof listMyExports>>>; mine: Part<Awaited<ReturnType<typeof listMyDeletions>>>; space: Part<Awaited<ReturnType<typeof listWorkspaceDeletions>>> | null; consent: Part<Awaited<ReturnType<typeof readConsentList>>> | null } | null = null;
  let supportAccess: { access: Awaited<ReturnType<typeof readSupportAccess>>; requests: VisitRequest[] } | null = null;
  if (section === "privacy") {
    try {
      const [exports, mine, space, consent] = await Promise.all([
        settle(() => listMyExports(user.accessToken, tenantId)), // (the person's list holds every workspace's copies: only this one's are kept)
        settle(() => listMyDeletions(user.accessToken)),
        tenant.role === "owner" ? settle(() => listWorkspaceDeletions(user.accessToken, tenantId)) : null,
        tenant.role === "viewer" ? null : settle(() => readConsentList(user.accessToken, tenantId)),
      ]);
      privacy = { exports, mine, space, consent };
      if (dpdpScreens() !== "off") dpdp = { consents: await readConsents(user.accessToken) };
      // SUPPORT_ACCESS_SCREENS (owner, 15 Dec 2026): the Owner's "Require my OK" switch (C1's /support-access); null = not offered
      if (supportAccessScreens()) supportAccess = tenant.role === "owner" ? { access: await readSupportAccess(user.accessToken, tenantId), requests: await readVisitRequests(user.accessToken, tenantId) } : { access: null, requests: [] };
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      escalate(error);
      throw error;
    }
  }
  const planCtx = { token: user.accessToken, tenantId };
  // the AI usage lives under "Plan & usage" (owner 31 Oct); a workspace with no plan tab keeps it under the business
  if (section === "plan" && admin) usage = await readUsageCached(user.accessToken, tenantId).catch(rethrowAuth);
  const [workspacePlan, planCatalogue] = section === "plan" ? await Promise.all([readWorkspacePlan(planCtx), readCatalogue(planCtx)]) : [null, null];
  const topups = section === "plan" ? await topupsPart({ token: user.accessToken, tenantId, lang, owner: tenant.role === "owner", plan: workspacePlan, catalogue: planCatalogue }) : null;
  const assistant = section === "assistant" ? await readAssistant({ token: user.accessToken, tenantId }, pack?.modules ?? null) : null;
  // under the assistant (job DP): its own voice, with consent, and the advanced call settings; each behind its own flag, the Owner only
  const assistantCtx = { token: user.accessToken, tenantId };
  const ownVoice = section === "assistant" && ownVoiceScreens() !== "off" ? await readOwnVoice(assistantCtx) : null;
  // "About my business": the notes the assistant reads (read here once; the screen then saves through its own route)
  const aboutApi = section === "assistant" ? apiFor(aboutBusinessScreens(), user.accessToken, tenantId) : null;
  const about = aboutApi ? await aboutApi.get().catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const autoReply = section === "assistant" && autoReplyScreens() !== "off" ? await readAutoReply(assistantCtx).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const replyPrice = section === "assistant" && autoReplyScreens() === "on" ? await readReplyPrice(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const returnCall = section === "assistant" && tenant.role === "owner" ? await readReturnCall(assistantCtx).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  // listening in and taking over a live call is not offered at launch (owner, 18 Nov; the API answers 409 takeover_unavailable): no switch here
  const pronunciation = section === "assistant" && pronunciationScreens() !== "off" ? await readPronunciation(assistantCtx).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const openingLine = section === "assistant" && openingLineScreens() !== "off" ? await readOpeningLine(assistantCtx) : null;
  // the voice picker (owner decision 28 Oct): one block per language the business talks in (its own languages and the assistant's main one, else the one in use) that the catalogue has a row for
  const voicePicker = section === "assistant" && voicePickerScreens() !== "off" ? await readVoicePicker(assistantCtx) : null;
  const pickerLangs: PickerLang[] = section === "assistant" && voicePicker?.mode === "ok" ? await getWorkspaceProfile(user.accessToken, tenantId).then((p) => p.languages, (e) => (e instanceof ApiAuthError ? redirect("/login") : [] as string[])).then((own) => pickerOrder([...own, ...(assistant?.mode === "ok" ? [assistant.settings.lang] : own.length === 0 ? [lang] : [])])) : [];
  const callSettings = section === "assistant" && callSettingsScreens() !== "off" ? await readCallSettings(assistantCtx, pack?.modules ?? null) : null;
  let theme: ThemePick = "system";
  try {
    theme = readTheme((await cookies()).get(THEME_COOKIE)?.value) ?? "system";
  } catch {
    /* outside a request: follow the system */
  }
  const activityRange: "today" | "week" = pick(query.range) === "week" ? "week" : "today";
  const activity = section === "activity" && workMode !== "off" ? { mode: workMode, range: activityRange, entries: await readActivity(workMode, { token: user.accessToken, tenantId }, activityRange).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) } : null;
  const limits = section === "limits" ? await readLimits({ token: user.accessToken, tenantId }).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const limitsRaw = section === "limits" ? await readLimitsRaw({ token: user.accessToken, tenantId }).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const tabs = [
    { key: "business", label: t("settings.tab.business") },
    { key: "profile", label: t("settings.tab.profile") },
    ...(hasPlan ? [{ key: "plan", label: t("plan.tab") }] : []),
    { key: "members", label: t("settings.tab.members") },
    ...(admin ? [{ key: "quotes", label: t("settings.tab.quotes") }] : []),
    ...(hasFields ? [{ key: "fields", label: t("settings.tab.fields") }] : []),
    { key: "data", label: t("settings.tab.data") },
    { key: "language", label: t("settings.tab.language") },
    // sidebar v2 (owner, 5 Nov): "Train how it talks" is in the menu (AI team), so its tab shows only while it is the open section
    ...(hasAssistant && section === "assistant" ? [{ key: "assistant", label: t("asst.tab") }] : []),
    ...(hasActivity ? [{ key: "activity", label: t("settings.tab.activity") }] : []),
    ...(tenant.role === "owner" ? [{ key: "agent", label: t("settings.tab.agent") }] : []),
    ...(hasLeadFinder ? [{ key: "leadfinder", label: t("lf.set.tab") }] : []),
    ...(appV4() ? [{ key: "notifications", label: t("settings.tab.notifications") }] : []),
    ...(appV4() && admin ? [{ key: "limits", label: t("settings.tab.limits") }] : []),
    { key: "security", label: t("settings.tab.security") },
    { key: "privacy", label: t("settings.tab.privacy") },
  ];
  const otherUnavailable = section === "assistant" && (ownVoice?.mode === "unavailable" || callSettings?.mode === "unavailable" || openingLine?.mode === "unavailable" || autoReply?.mode === "unavailable" || pronunciation?.mode === "unavailable" || (about && !about.ok));
  const assistantExtras = {
    basics: (
                    <>
                    {voicePicker?.mode === "ok" ? (
                      <VoicePicker
                        id="voice"
                        gender={voicePicker.data.gender}
                        words={wordsFor(lang, ["vp."])}
                        rows={pickerLangs.map((l) => ({ language: l, voices: voicePicker.data.voices.filter((v) => v.language === l), choice: voicePicker.data.choices[l] ?? null }))}
                        langNames={CALL_LANG_NAMES}
                        canEdit={admin}
                        endpoint={`${base}/voice-pick`}
                        mock={voicePickerScreens() === "mock"}
                        actions={{ choose: chooseVoiceAction.bind(null, tenantId), setGender: chooseVoiceGenderAction.bind(null, tenantId) }}
                      />
                    ) : null}
                    </>
                  ),
                  knowledge: about?.ok ? (
                    <>
                    {about?.ok ? (
                      <AboutBusiness
                        words={wordsFor(lang, ["ctx.", "enh."])}
                        initial={about.data}
                        endpoint={`${base}/context`}
                        canEdit={tenant.role === "owner" || tenant.role === "admin"}
                        lang={lang}
                        sourcesHref={`${base}/lead-sources`}
                        example={exampleFor(pack?.packId, "notes_what_we_sell", lang)}
                        enhance={tenant.role === "owner" || tenant.role === "admin" ? enhanceAction.bind(null, tenantId) : undefined}
                      />
                    ) : null}
                    </>
                  ) : null,
                  behaviour: (
                    <>
                    {talkTrainingScreens() && tenant.role === "owner" ? (
                      <section className={surface} data-part="tt-moved">
                        <p className="text-base">{t("tt.open")}</p>
                        <Link href={`${base}/ai-team/training`} className={`${quietButton} mt-2`}>
                          {t("tt.open.link")}
                        </Link>
                      </section>
                    ) : null}
                    {autoReply?.mode === "ok" ? (
                      <AutoReply
                        words={wordsFor(lang, ["ar."], ["today.err.mfa.link"])}
                        initial={autoReply.data}
                        systemOn={autoReply.systemOn ?? null}
                        cost={replyPrice ? <ReplyPriceForOwner price={replyPrice} lang={lang} base={base} owner={tenant.role === "owner"} /> : null}
                        canEdit={tenant.role === "owner"}
                        change={setAutoReplyAction.bind(null, tenantId)}
                        securityHref="/app/security"
                      />
                    ) : null}
                    {returnCall ? <ReturnCallSwitch words={wordsFor(lang, ["rcs."])} initial={returnCall} change={setReturnCallAction.bind(null, tenantId)} /> : null}
                    </>
                  ),
                  pronunciation: pronunciation?.mode === "ok" ? (
                    <>
                    {pronunciation?.mode === "ok" ? (
                      <Pronunciation
                        offered={offeredLangs(moreLanguages())}
                        words={wordsFor(lang, ["pr."])}
                        initial={pronunciation.data}
                        canEdit={tenant.role === "owner" || tenant.role === "admin"}
                        endpoint={`${base}/pronunciation`}
                        previewEndpoint={`${base}/pronunciation-preview`}
                        langNames={CALL_LANG_NAMES}
                        defaultLang={(CALL_LANGS as readonly string[]).includes(lang) ? (lang as CallLang) : "en"}
                        businessName={tenant.name}
                        city={businessProfile?.town ?? null}
                      />
                    ) : null}
                    </>
                  ) : null,
                  advanced:
                    ownVoice?.mode === "ok" || callSettings?.mode === "ok" || otherUnavailable ? (
                      <>
                      {ownVoice?.mode === "ok" ? (
                        <OwnVoice
                          words={wordsFor(lang, ["ov."], ["today.err.mfa", "today.err.mfa.link"])}
                          voice={ownVoice.voice}
                          canEdit={tenant.role === "owner"}
                          endpoint={`${base}/own-voice`}
                          actions={{ sentence: sentenceAction.bind(null, tenantId), remove: deleteVoiceAction.bind(null, tenantId) }}
                        />
                      ) : null}
                      {callSettings?.mode === "ok" ? (
                        <CallSettingsAdvanced
                          words={wordsFor(lang, ["calls.", ...(jobsScreens() !== "off" ? ["jobs.rules."] : [])], ["asst.hours.from", "asst.hours.to", "asst.hours.t", ...["mon", "tue", "wed", "thu", "fri", "sat", "sun"].map((d) => `asst.day.${d}`), "today.err.mfa", "today.err.mfa.link"])}
                          initial={callSettings.settings}
                          canEdit={tenant.role === "owner"}
                          mock={callSettingsScreens() === "mock"}
                          simple={sentenceForms()}
                          saved={callSettings.saved}
                          unfold={pick(query.open) === "calls"}
                          actions={{ save: saveCallSettingsAction.bind(null, tenantId) }}
                        />
                      ) : null}
                      {ownVoice?.mode === "unavailable" || callSettings?.mode === "unavailable" || openingLine?.mode === "unavailable" || autoReply?.mode === "unavailable" || pronunciation?.mode === "unavailable" || (about && !about.ok) ? (
                        <section className={surface}>
                          <p className="text-sm text-muted">{t("frame.notyet")}</p>
                        </section>
                      ) : null}
                      </>
                    ) : null,
                };
  // opened from a settings card ("Change" / "Open" on Your business, Account, Calls, Your assistant): only the asked form, under its own name, with the way back to that card page; no tab rows (owner, 25 Dec 2026). "All settings" opened on purpose keeps the tabs.
  const fromRaw = typeof query.from === "string" ? query.from : null;
  const from = fromRaw && (FOCUS_FROM as readonly string[]).includes(fromRaw) ? (fromRaw as (typeof FOCUS_FROM)[number]) : null;
  const focusTitle = from ? (tabs.find((x) => x.key === section)?.label ?? t("nav.item.settings")) : null;
  return (
    <main className={pageMain} lang={lang}>
      {from ? (
        <p className="m-0 mb-2" data-part="settings-back">
          <Link href={`${base}/settings/${from}`} className={quietButton}>
            {t("settings.focus.back", { page: t(`sg.g.${from}`) })}
          </Link>
        </p>
      ) : null}
      <PageTop title={focusTitle ?? t("nav.item.settings")} />
      {from ? null : helpTipFor(lang, base, "settings")}
      {from ? null : settingsOpen() ? (
        <SettingsSections
          label={t("settings.parts_label")}
          selectLabel={t("set.g.section")}
          groups={(
            [
              ["business", "set.g.business", ["business", "profile", "plan", "fields"]], // plan-id-ok: these are Settings section keys ("business" is the Business tab, "plan" the Plan tab), not plan ids
              ["team", "set.g.team", ["members"]],
              ["assistant", "set.g.assistant", ["assistant", "activity", "leadfinder"]],
              ["quotes", "set.g.quotes", ["quotes", "agent", "limits"]],
              ["language", "set.g.language", ["language", "notifications"]],
              ["more", "set.g.more", ["data", "security", "privacy"]],
            ] as const
          ).map(([key, labelKey, keys]) => ({ key, label: t(labelKey), items: tabs.filter((x) => (keys as readonly string[]).includes(x.key)).map((x) => ({ key: x.key, label: x.label, href: `${base}/settings?section=${x.key}`, current: x.key === section })) }))}
        />
      ) : (
        <SectionTabs label={t("settings.parts_label")} items={tabs.map((x) => ({ key: x.key, label: x.label, href: `${base}/settings?section=${x.key}`, current: x.key === section }))} />
      )}
      <div className="mt-6 max-w-3xl space-y-4">
        {previewAllowed() ? (
          <p className="m-0" data-part="preview-link">
            <Link href="/app/preview" className={btnQuiet}>
              {t("preview.title")}
            </Link>
          </p>
        ) : null}
        {section === "business" ? (
          <>
            {businessProfile ? (
              <section className={surface} aria-label={t("settings.biz.title")}>
                {jobsScreens() !== "off" ? (
                  <>
                    <h2 className="mb-3 text-xl font-semibold">{t("settings.biz.title")}</h2>
                    <BusinessSimple
                      plain={settingsOpen()}
                      variant="page"
                      words={wordsFor(lang, ["settings.biz.", "jobs.set.", "set.f."])}
                      action={saveBusinessAction.bind(null, tenantId)}
                      name={businessProfile.name}
                      town={businessProfile.town ?? ""}
                      languages={businessProfile.languages.length > 0 ? businessProfile.languages : [lang]}
                      choices={shownWithSaved(BUSINESS_LANGUAGES, businessProfile.languages)}
                      canEdit
                      examples={examplesFor(pack?.packId, ["shop_name", "town", "address"], lang)}
                      owner={workspace && typeList && typeList.groups.length > 0 ? { groups: typeList.groups, typeWords: typeList.words, otherId: typeList.otherId, type: workspace.type, typeLabel: workspace.typeLabel ?? "", phone: workspace.phone ?? "" } : null}
                    />
                  </>
                ) : (
                  <BusinessForm
                    action={saveBusinessAction.bind(null, tenantId)}
                    words={wordsFor(lang, ["settings.biz."])}
                    name={businessProfile.name}
                    town={businessProfile.town ?? ""}
                    languages={businessProfile.languages.length > 0 ? businessProfile.languages : [lang]}
                    choices={shownWithSaved(BUSINESS_LANGUAGES, businessProfile.languages)}
                    usedIn={workspace?.nameUsedIn ?? []}
                    owner={workspace && typeList && typeList.groups.length > 0 ? { groups: typeList.groups, typeWords: typeList.words, otherId: typeList.otherId, type: workspace.type, typeLabel: workspace.typeLabel ?? "", phone: workspace.phone ?? "" } : null}
                  />
                )}
                {workspace ? <BusinessLogo action={logoAction.bind(null, tenantId)} words={wordsFor(lang, ["settings.biz.logo."])} logoUrl={workspace.logoUrl} initial={businessProfile.name.slice(0, 1).toUpperCase()} /> : null}
              </section>
            ) : null}
            {finish && finish.done < finish.total ? (
              settingsOpen() ? (
                <p data-start="line" className="m-0 text-[15px] text-muted">
                  {t("start.title")} · {t("start.count", { done: finish.done, total: finish.total })}
                  {finish.next?.href ? (
                    <>
                      {" · "}
                      <Link prefetch={false} href={finish.next.href.startsWith("/app") ? finish.next.href : `${base}${finish.next.href}`} className="font-semibold text-ink underline underline-offset-4">
                        {t("start.next")}
                      </Link>
                    </>
                  ) : null}
                </p>
              ) : (
                <ActivationCard activation={finish} base={base} t={t} hide={setStepHiddenAction.bind(null, tenantId)} hidden={putAway} />
              )
            ) : null}
            <section className={surface} aria-label={t("settings.tab.business")}>
              <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {businessProfile ? null : (
                <div>
                  <dt className="text-sm text-muted">{t("settings.business.name")}</dt>
                  <dd className="font-display text-xl font-semibold">{tenant.name}</dd>
                </div>
                )}
                <div>
                  <dt className="text-sm text-muted">{t("settings.business.plan")}</dt>
                  <dd data-part="business-plan" className="font-display text-xl font-semibold">{earlyAccess() ? t("frame.early") : (wallet?.exempt ?? planText(plan, labels, wallet) ?? t("frame.notyet"))}</dd>
                </div>
                <div>
                  <dt className="text-sm text-muted">{t("settings.business.url")}</dt>
                  <dd className={breakAll}>{tenant.slug}</dd>
                </div>
              </dl>
            </section>
            {profile ? (
              profile.ok ? (
                <GstinForm words={wordsFor(lang, ["gst."], ["dta.btn.working"])} title={t("gst.shop.title")} intro={t("gst.shop.intro")} initial={profile.data} canEdit={admin} needsSecondStep save={saveShopGstinAction.bind(null, tenantId)} />
              ) : (
                <PartProblem kind={profile.kind} retryAfter={profile.retryAfter} words={wordsFor(lang, ["apierr.", "problem."])} title={t("gst.shop.title")} />
              )
            ) : null}
            {admin && !hasPlan ? (
              <section className={surface} aria-labelledby="usage-heading">
                <h2 id="usage-heading" className="mb-3 text-xl font-semibold">
                  {t("frame.aiusage")}
                </h2>
                <UsageCard usage={usage} labels={labels} />
              </section>
            ) : null}
          </>
        ) : null}
        {section === "profile" ? (
          <section className={surface} aria-label={t("settings.tab.profile")}>
            {mine?.ok ? (
              <MyProfile
                words={wordsFor(lang, ["settings.me."])}
                name={mine.data.displayName ?? ""}
                addressAs={mine.data.addressAs}
                language={mine.data.language ?? lang}
                choices={shownWithSaved(PROFILE_LANGUAGES, [mine.data.language])}
                pictureUrl={mine.data.pictureUrl}
                own={mine.data.picture === "own"}
                email={user.email}
                save={saveMyProfileAction.bind(null, tenantId)}
                picture={pictureAction.bind(null, tenantId)}
              />
            ) : mine ? (
              <PartProblem kind={mine.kind} retryAfter={mine.retryAfter} words={wordsFor(lang, ["apierr.", "problem."])} title={t("settings.tab.profile")} />
            ) : null}
          </section>
        ) : null}
        {section === "plan" && showTier && finder ? (
          <TierCard
            words={withModuleWords(wordsFor(lang, ["tier."]), audienceModules(finder.audience))}
            plan={finder.plan}
            items={includedFor(pack?.modules ?? null, finder.access !== "hidden")}
            move={tenant.role !== "owner" ? null : planScreens() !== "off" ? { kind: "plans", href: `${base}/plans` } : { kind: "write", email: ADDRESSES.billing }}
          />
        ) : null}
        {section === "plan" && planScreens() !== "off" ? (
          <PlanSection
            words={wordsFor(lang, ["plan.", "pay."], ["frame.notyet"])}
            plan={workspacePlan}
            def={planCatalogue ? planById(workspacePlan?.planId ?? null, planCatalogue) : null}
            trialDays={planCatalogue?.trial.days ?? CATALOGUE.trial.days}
            now={clock()}
            canChange={tenant.role === "owner"}
            mock={FAKE_CHECKOUT}
            pickerHref={`${base}/plans`}
            contactEmail={ADDRESSES.billing}
            usageBars={topupScreens() === "off"}
            actions={{ start: startPlanAction.bind(null, tenantId), cancel: cancelPlanAction.bind(null, tenantId), fix: planScreens() === "mock" ? fixPlanPaymentAction.bind(null, tenantId) : null, endTrial: planScreens() === "mock" ? endPlanTrialAction.bind(null, tenantId) : null }}
          />
        ) : null}
        {topups}
        {section === "plan" && admin ? (
          <section className={surface} aria-labelledby="usage-heading">
            <h2 id="usage-heading" className="mb-3 text-xl font-semibold">
              {t("frame.aiusage")}
            </h2>
            <UsageCard usage={usage} labels={labels} />
          </section>
        ) : null}
        {section === "assistant" && assistant ? (
          <>
            {assistant.mode === "unavailable" ? (
              <section className={surface} aria-label={t("asst.tab")}>
                <p className="text-sm text-muted">{t("frame.notyet")}</p>
              </section>
            ) : null}
            {assistant.mode !== "ok" ? (
              <PanelTabs
                label={t("asst.tabs.label")}
                sections={[
                  { id: "basics", label: t("asst.tabs.basics"), node: assistantExtras.basics },
                  ...(assistantExtras.knowledge ? [{ id: "knowledge", label: t("asst.tabs.knowledge"), node: assistantExtras.knowledge }] : []),
                  { id: "behaviour", label: t("asst.tabs.behaviour"), node: assistantExtras.behaviour },
                  ...(assistantExtras.pronunciation ? [{ id: "pronunciation", label: t("asst.tabs.pronunciation"), node: assistantExtras.pronunciation }] : []),
                  ...(assistantExtras.advanced ? [{ id: "advanced", label: t("asst.tabs.advanced"), node: assistantExtras.advanced }] : []),
                ]}
              />
            ) : null}
            {assistant.mode === "ok" ? (
              <AssistantSettings
                offered={offeredLangs(moreLanguages())}
              words={withModuleWords(wordsFor(lang, jobsScreens() !== "off" ? ["asst.", "jobs.set.b."] : ["asst."], ["bv.speaking.in"]), pack)}
              simple={sentenceForms()}
              initial={assistant.settings}
              profile={assistantProfile(pack?.modules ?? null)}
              shop={tenant.name}
              langs={CALL_LANG_NAMES}
              canEdit={tenant.role === "owner"}
              testMode={assistantScreens() === "mock"}
              saved={assistant.saved}
              actions={{ save: saveAssistantAction.bind(null, tenantId), testCall: testCallAction.bind(null, tenantId) }}
              samples={voiceSampleScreens() !== "off" ? { endpoint: `/app/tenants/${tenantId}/voice-sample`, mock: voiceSampleScreens() === "mock" } : null}
              voiceInUse={voicePicker?.mode === "ok" && assistant?.mode === "ok" ? ((v) => (v ? { name: v.name, label: v.label } : null))(inForce(voicePicker.data, assistant.settings.lang as PickerLang)) : null}
              defaultName={withNamedAssistant("{assistant}", DEFAULT_ASSISTANT_NAME, lang)}
              openingLine={openingLine?.mode === "ok" ? { lines: openingLine.data.lines, defaults: openingLine.data.defaults } : null}
                extras={assistantExtras}
              />
            ) : null}
          </>
        ) : null}
        {section === "members" ? (
          <section className={surface} aria-label={t("settings.tab.members")}>
            <p className={mutedText}>{t("settings.members.note")}</p>
            <p className="mt-3">
              <a className={link} href={`/app/tenants/${tenantId}/team`} data-part="invite-link">{t("settings.members.invite")}</a>
            </p>
            {members === null ? (
              <p className="mt-4 text-sm text-muted">{t("frame.notyet")}</p>
            ) : (
              <ul className={listPlain}>
                {members.map((m) => (
                  <li key={m.user_id} className={memberRow}>
                    <span className="flex min-w-0 items-center gap-3 truncate font-medium">
                      <Avatar url={people.find((p) => p.userId === m.user_id)?.pictureUrl ?? null} letters={lettersOf(m.display_name, null)} className="grid size-9 shrink-0 place-items-center rounded-full bg-charcoal text-sm font-semibold text-on-charcoal" />
                      {m.display_name ?? m.role}
                      {m.user_id === user.id ? <span className={youMark}>({t("settings.members.you")})</span> : null}
                    </span>
                    <Pill tone="neutral">{m.role}</Pill>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ) : null}
        {section === "fields" ? (
          <FieldsSection
            fields={fieldList ?? []}
            entities={fieldEntities}
            available={fieldList !== null}
            canEdit={admin}
            notice={(["added", "updated", "unavailable", "mfa", "invalid", "role", "limit", "failed"] as const).find((n) => n === pick(query.fieldnote)) ?? null}
            lang={lang}
            add={addFieldAction.bind(null, tenantId)}
            setActive={setFieldActiveAction.bind(null, tenantId)}
            update={updateFieldAction.bind(null, tenantId)}
            t={t}
          />
        ) : null}
        {section === "data" && dataParts ? (
          <DataSection
            tenantId={tenantId}
            words={withModuleWords(wordsFor(lang, ["dta.", "apierr.", "problem.", "catalogue.stock."]), pack)}
            admin={admin}
            formats={dataParts.formats}
            jobs={dataParts.jobs}
            feed={dataParts.feed}
            makeFeed={makeCalendarFeedAction.bind(null, tenantId)}
            revokeFeed={revokeCalendarFeedAction.bind(null, tenantId)}
          />
        ) : null}
        {section === "data" && leadsScreens() !== "off" && pack?.modules.includes("enquiries") !== false ? (
          <section className={`${surface} mt-4`} aria-label={t("settings.scoring.title")}>
            <h2 className={`${pageH2} mt-0`}>{t("settings.scoring.title")}</h2>
            <p className={mutedText}>{t("settings.scoring.text")}</p>
            <p className="mt-3">
              <Link href={`${base}/review`} className={btnQuiet}>
                {t("settings.scoring.open")}
              </Link>
            </p>
          </section>
        ) : null}
        {section === "language" ? (
          <section className={surface} aria-label={t("settings.tab.language")}>
            {jobsScreens() !== "off" ? (
              <>
                <h2 className={`${pageH2} mt-0`}>{t("sv6.lang.title")}</h2>
                <LanguageSimple plain={settingsOpen()} bare words={wordsFor(lang, ["jobs.set.", "settings.biz.", "settings.language.", "set.f."])} lang={lang} theme={theme} assistant={workspace ? { name: workspace.name, town: workspace.city ?? "", languages: workspace.languages.filter((l) => (BUSINESS_LANGUAGES as readonly string[]).includes(l)), choices: shownWithSaved(BUSINESS_LANGUAGES, workspace.languages.filter((l) => (BUSINESS_LANGUAGES as readonly string[]).includes(l))), save: saveBusinessAction.bind(null, tenantId) } : null} />
              </>
            ) : (
              <>
                <h2 className={`${pageH2} mt-0`}>{t("settings.language.language")}</h2>
                <LangSelect lang={lang} label={authT(lang)("lang.label")} />
                <h2 className={pageH2}>{t("settings.language.appearance")}</h2>
                <ThemeChoice initial={theme} label={t("settings.language.appearance")} words={{ system: t("settings.theme.system"), light: t("settings.theme.light"), dark: t("settings.theme.dark") }} />
              </>
            )}
          </section>
        ) : null}
        {section === "agent" ? (
          <div className="flex flex-col gap-5">
            {jobsScreens() !== "off" ? (
              // JOBS: the three forms as one page of sentences with the choice inside and ONE Save (the same three actions)
              sending ? (
                <AutomationSimple plain={settingsOpen()} mfa={user.hasSecondFactor} words={words} settings={sending} reminders={reminders} actions={{ saveSending: saveSendingAction.bind(null, tenantId), saveQuietHours: saveQuietHoursAction.bind(null, tenantId), saveReminders: saveRemindersAction.bind(null, tenantId) }} />
              ) : (
                <UnreadCard note={t("frame.notyet")} />
              )
            ) : (
              <>
                {sending ? <SendingForm mfa={user.hasSecondFactor} words={words} settings={sending} save={saveSendingAction.bind(null, tenantId)} /> : <UnreadCard note={t("frame.notyet")} />}
                {sending ? <QuietHoursForm mfa={user.hasSecondFactor} words={words} settings={sending} reminders={reminders} save={saveQuietHoursAction.bind(null, tenantId)} /> : <UnreadCard note={t("frame.notyet")} />}
                {reminders ? <RemindersForm mfa={user.hasSecondFactor} words={words} settings={reminders} save={saveRemindersAction.bind(null, tenantId)} /> : <UnreadCard note={t("frame.notyet")} />}
              </>
            )}
            <SystemSwitchCard words={words} settings={sending} />
            <SchedulerCard words={words} status={scheduler} now={clock()} />
          </div>
        ) : null}
        {section === "leadfinder" ? finderSettings ? <FinderSettingsForm words={withModuleWords(wordsFor(lang, ["lf.set.", "apierr."], ["lf.working"]), audienceModules(finder?.audience ?? "businesses"))} initial={finderSettings} save={saveFinderSettingsAction.bind(null, tenantId)} /> : <UnreadCard note={t("frame.notyet")} /> : null}
        {section === "quotes" ? (
          <div className={surface} data-part="quotes-section">
            {await QuotePolicySection({ accessToken: user.accessToken, tenantId, role: tenant.role, secondFactorMissing: secondFactorNeeded(user), lang, saved: pick(query.saved) === "1" })}
          </div>
        ) : null}
        {section === "limits" ? <LimitsView limits={limits} words={wordsFor(lang, ["lim."])} /> : null}
        {section === "limits" && limitsRaw ? <LimitsControls words={wordsFor(lang, ["lim."], ["li.reload"])} limits={limitsRaw} isOwner={tenant.role === "owner"} put={putLimitsAction.bind(null, tenantId)} /> : null}
        {section === "notifications" ? jobsScreens() !== "off" ? <NotificationsSimple plain={settingsOpen()} words={wordsFor(lang, ["nset.", "jobs.set."])} /> : <NotificationsSettings words={wordsFor(lang, ["nset."])} /> : null}
        {section === "security" ? (
          <section className={`${surface} flex flex-col gap-3`} aria-label={t("settings.security.title")}>
            <h2 className="text-xl font-semibold">{t("settings.security.title")}</h2>
            <p className="text-base text-muted">{t("settings.security.why")}</p>
            <div className="flex flex-wrap items-center gap-3">
              <ShieldCheck className={`size-6 shrink-0 ${user.hasSecondFactor ? "text-green-text" : "text-muted"}`} aria-hidden="true" />
              <p className="min-w-0 flex-1 font-medium">{user.hasSecondFactor ? t("settings.security.on") : t("settings.security.off")}</p>
              <Link href="/app/security" className={link}>
                {user.hasSecondFactor ? t("settings.security.manage") : t("settings.security.turnon")}
              </Link>
            </div>
          </section>
        ) : null}
        {section === "security" ? (
          <section className={`${surface} flex flex-col gap-3`} aria-label={t("settings.security.all.t")} data-part="signout-all">
            <h2 className="text-xl font-semibold">{t("settings.security.all.t")}</h2>
            <p className="text-base text-muted">{t("settings.security.all.d")}</p>
            {pick(query.signout) === "failed" ? (
              <p role="alert" className="rounded-lg border border-red-text bg-red-bg px-3 py-2 text-sm font-medium text-red-text">
                {t("settings.security.all.failed")}
              </p>
            ) : null}
            <form action={signOutEverywhereAction}>
              <button type="submit" className="inline-flex min-h-11 items-center justify-center rounded-md border border-red-text bg-red-bg px-[18px] text-[15px] font-semibold text-red-text hover:brightness-95">
                {t("settings.security.all.btn")}
              </button>
            </form>
          </section>
        ) : null}
        {section === "activity" && activity ? (
          <AssistantActivity entries={activity.entries} range={activity.range} words={wordsFor(lang, ["asstact.", "bv.work.step.err."])} lang={lang} base={base} canUndo={tenant.role === "owner"} mode={activity.mode} />
        ) : null}
        {section === "privacy" && supportAccess ? (
          <SupportAccessCard words={wordsFor(lang, ["sa."])} initial={supportAccess.access} owner={tenant.role === "owner"} locale={lang === "en" ? "en-IN" : `${lang}-IN`} now={clock()} set={setRequireOkAction.bind(null, tenantId)} approve={approveVisitAction.bind(null, tenantId)} requests={supportAccess.requests} decide={decideVisitRequestAction.bind(null, tenantId)} />
        ) : null}
        {section === "privacy" && privacy ? (
          <PrivacySection
            tenantId={tenantId}
            words={wordsFor(lang, jobsScreens() !== "off" ? ["prx.", "apierr.", "problem.", "dpdp.", "jobs.set.b."] : ["prx.", "apierr.", "problem.", "dpdp."], ["dta.btn.working", "dta.col.name", "settings.privacy.erasure", "settings.privacy.suppression", "settings.privacy.note"])}
            role={tenant.role}
            email={user.email ?? ""}
            workspaceName={tenant.name}
            simple={jobsScreens() !== "off"}
            exports={privacy.exports}
            myDeletions={privacy.mine}
            workspaceDeletions={privacy.space}
            consent={privacy.consent}
            now={clock()}
            lang={lang}
            dpdp={dpdp ? { consents: dpdp.consents, setMarketing: setMarketingAction.bind(null, tenantId), grievance: grievanceAction.bind(null, tenantId), days: RESPONSE_DAYS.grievances, privacyEmail: ADDRESSES.privacy, name: user.displayName ?? "" } : null}
            actions={{
              requestExport: requestExportAction.bind(null, tenantId),
              getExport: getExportAction.bind(null, tenantId),
              openLink: exportLinkAction.bind(null, tenantId),
              requestAccountDeletion: requestAccountDeletionAction.bind(null, tenantId),
              cancelAccountDeletion: cancelAccountDeletionAction.bind(null, tenantId),
              requestWorkspaceDeletion: requestWorkspaceDeletionAction.bind(null, tenantId),
              cancelWorkspaceDeletion: cancelWorkspaceDeletionAction.bind(null, tenantId),
              executeWorkspaceDeletion: executeWorkspaceDeletionAction.bind(null, tenantId),
            }}
          />
        ) : null}
      </div>
    </main>
  );
}

/** The lines of "What's included" this business can have at all (owner decision 4 Nov): quotes and the weekly report only for a business type that has them (no pack: the product as it always was), the Lead Finder only where it could be here. */
function includedFor(modules: readonly string[] | null, finder: boolean): Included[] {
  const has = (m: string) => modules === null || modules.includes(m);
  return ["leads", "followups", ...(has("quotes") ? ["quotes" as const] : []), "assistant", ...(has("reports") ? ["reports" as const] : []), ...(finder ? ["finder" as const] : [])];
}
