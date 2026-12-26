import { notFound, redirect } from "next/navigation";

import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { PageHeader } from "@/components/v2/app/ds/PageHeader";
import { StatusPill } from "@/components/v2/app/ds/StatusPill";
import { GoLiveButton } from "@/components/v2/app/my-assistant/GoLiveButton";
import { GoLivePanel, STATE_PILL } from "@/components/v2/app/my-assistant/GoLivePanel";
import { PracticePanel } from "@/components/v2/app/my-assistant/LazyMyAssistant";
import { MyAssistantLayout } from "@/components/v2/app/my-assistant/Layout";
import { TrainSections } from "@/components/v2/app/my-assistant/TrainSections";
import { SECTIONS, type Section } from "@/components/v2/app/my-assistant/tabs";
import { ApiDownV2, NotShownV2 } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { appT } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { TALK_WORDS } from "@/lib/browser-voice/talk-words";
import { practiceEmployees } from "@/lib/employees/practice";
import { getProfile } from "@/lib/api/profile";
import { businessLanguage, practiceStartLanguage } from "@/lib/assistant/business-language";
import { getTalkTraining } from "@/lib/api/talk-training";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { readPhoneKnows } from "@/lib/assistant-status/knows";
import { readKnows } from "@/lib/api/assistant-knows";
import { KNOWS_WORDS, KnowsOverview } from "@/components/v2/app/knows/KnowsList";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { CALL_LANG_NAMES, CALL_LANGS, type CallLang } from "@/lib/assistant/types";
import { requireUser } from "@/lib/auth/session";
import { readPackCached } from "@/lib/packs/read";
import { exampleFor } from "@/lib/examples/examples";
import { appV4, assistantStatusScreens, designV6, employeeCopyScreens, talkTrainingScreens, teachScreens, testCallButtons, myAssistantOpen } from "@/lib/screens/flag";

import { goLiveOrPauseAction } from "../my-assistant-actions";
import { practiceCallAction } from "../talk-training-actions";
import { teachAction, undoTeachAction } from "../teach-actions";
import { readKnowledgeTab, readRulesTab, readVoiceTab } from "./my-assistant-data";
import { knowledgeTab, practiceTab, rulesTab, voiceTab } from "./tab-bodies";
import { partsWords } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";

const uiCall = (lang: Lang): CallLang => ((CALL_LANGS as readonly string[]).includes(lang) ? (lang as CallLang) : "en");

/**
 * /app/tenants/[tenantId]/my-assistant (DESIGN_V6; the Owner and Admin): the assistant's own page. The header shows its state (Not live / In training / Live) and, for the Owner, Go live / Pause; the tabs are Knowledge, Voice & tone, Rules, Practice and Go live, each with "Using defaults" while its part has not been
 * changed; the Practice panel sits on the right of every tab. The tabs REUSE the working parts of Settings > AI assistant, Train how it talks and the Lead Desk setup. A plain 404 where DESIGN_V6 is off; the old pages keep working.
 */
/** `which`: "overview" (the status card, /my-assistant) or one section of Train how it talks (/ai-team/training?section=). */
export async function renderMyAssistant(tenantId: string, which: "overview" | Section) {
  if (!designV6() || !isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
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
  const t = appT(lang) as (key: string, vars?: Record<string, string | number>) => string;
  const base = `/app/tenants/${tenantId}`;
  if (tenant.role !== "owner" && tenant.role !== "admin") return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={t("mya.title")} message={t("mya.rolesonly")} />;
  const owner = tenant.role === "owner";
  const tab = which;
  // the whole "What your assistant knows" list on the Overview (the same read as Today's card, so the two never disagree; planner, 25 Dec 2026)
  const [status, knows, knowsAll] = await Promise.all([readAssistantStatus(user.accessToken, tenantId), readPhoneKnows(user.accessToken, tenantId), which === "overview" ? readKnows(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : Promise.resolve(null)]);
  const common = { lang, t, tenantId, base, owner };
  const ctx = { token: user.accessToken, tenantId, userId: user.id, modules: tab === "rules" ? ((await readPackCached(user.accessToken, tenantId).catch(() => null))?.modules ?? null) : null };

  // a SERVER ACTION bound to the workspace (a local function cannot be passed to the client button: it made the page fail on staging, 13 Nov)
  const act = goLiveOrPauseAction.bind(null, tenantId);
  const buttonWords = wordsFor(lang, ["mya.missing.", "mya.err.", "mya.live", "mya.pause", "mya.golive", "mya.working", "mya.owneronly"]);
  const goLive = status ? <GoLiveButton words={buttonWords} state={status.state} canGoLive={status.canGoLive} missing={status.missing} owner={owner} act={act} base={base} /> : null;

  const testCallHref = appV4() && testCallButtons() && owner ? `${base}/calls?test=1` : null;
  const language = uiCall(lang);
  // the live Practice conversation starts in the business's own language (Telugu when it is ticked), not the app's: the voice follows it
  const businessLang = businessLanguage((await getProfile(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)))?.languages ?? []);
  // ...and first of all in the language the phone line answers in, like a real call (owner, 24 Dec 2026; C1's line_language); an older API or no phone side = the business's language as before
  const lineLang = talkTrainingScreens() ? await getTalkTraining(user.accessToken, tenantId).then((s) => s.lineLanguage ?? null, () => null) : null;
  const teach = teachScreens() !== "off" ? { save: teachAction.bind(null, tenantId), undo: undoTeachAction.bind(null, tenantId) } : null;
  const body =
    tab === "knowledge" ? (
      knowledgeTab({ ...common, practiceLang: CALL_LANGS.find((l) => l === practiceStartLanguage(lineLang, businessLang)) ?? language, data: await readKnowledgeTab(ctx), business: tenant.name, notesExample: exampleFor((await readPackCached(user.accessToken, tenantId).catch(() => null))?.packId, "notes_what_we_sell", lang) })
    ) : tab === "voice" ? (
      voiceTab({ ...common, data: await readVoiceTab(ctx), business: tenant.name.replace(/\s*\((demo|synthetic)\)\s*$/i, "").trim(), pack: (await readPackCached(user.accessToken, tenantId).catch(() => null))?.packId ?? null, ownerFirst: user.displayName?.trim().split(/\s+/)[0] ?? null, testCallHref })
    ) : tab === "rules" ? (
      rulesTab({ ...common, data: await readRulesTab(ctx) })
    ) : tab === "practice" ? (
      practiceTab({ t, phone: testCallHref !== null })
    ) : (
      <GoLivePanel words={wordsFor(lang, ["mya.g.", "mya.missing.", "mya.tab.", "mya.knows.", "nav.assistant."])} base={base} status={status} button={null} mock={assistantStatusScreens() === "mock"} knows={knows} knowsFull={knowsAll?.available ? <KnowsOverview knows={knowsAll} words={wordsFor(lang, KNOWS_WORDS)} lang={lang} base={base} owner={owner} hasCatalogue={(await readPackCached(user.accessToken, tenantId).catch(() => null))?.modules?.includes("catalogue") ?? false} /> : null} />
    );
  return (
    <main className={pageMain} lang={lang} {...(myAssistantOpen() ? { "data-mya-over": "" } : {})}>
      {helpTipFor(lang, base, "myassistant", true)}
      <PageHeader
        title={tab === "overview" ? t("mya.title") : t("mya.title.teach")}
        sub={tab === "overview" ? t("mya.sub") : t("tt.sub")}
        badge={status ? <StatusPill status={STATE_PILL[status.state]}>{t(`nav.assistant.${status.state}`)}</StatusPill> : null}
        right={goLive}
      />
      <MyAssistantLayout
        sections={tab === "overview" ? null : <TrainSections words={wordsFor(lang, ["mya.tab", "mya.defaults", "mya.sections"])} base={base} current={tab} usingDefaults={status?.usingDefaults ?? []} />}
        body={body}
        panel={
          <PracticePanel
            words={wordsFor(lang, ["mya.p.", "pr.", ...TALK_WORDS, "tt.practice."])}
            language={language}
            langName={CALL_LANG_NAMES[language]}
            practice={talkTrainingScreens() ? practiceCallAction.bind(null, tenantId) : null}
            teach={teach}
            voiceLanguage={practiceStartLanguage(lineLang, businessLang)}
            employees={await practiceEmployees(user.accessToken, tenantId)}
            typedToo={employeeCopyScreens()}
            testCallHref={testCallHref}
          />
        }
      />
    </main>
  );
}
