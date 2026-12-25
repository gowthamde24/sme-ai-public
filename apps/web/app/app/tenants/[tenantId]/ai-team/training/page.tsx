import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { TalkTraining } from "@/components/v2/app/assistant/LazyTalkTraining";
import { ApiDownV2, NotShownV2, PageTop } from "@/components/v2/app/parts";
import { pageMain, surface } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { appT } from "@/i18n/app";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { CALL_LANG_NAMES } from "@/lib/assistant/types";
import { ApiAuthError, ApiRequestError, fetchTenant, publicApiBase } from "@/lib/api/client";
import { voiceSocketUrl } from "@/lib/browser-voice/protocol";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { getTalkTraining } from "@/lib/api/talk-training";
import { exampleByLang, examplesFor } from "@/lib/examples/examples";
import { LANGS } from "@/i18n/lang";
import { readPackCached } from "@/lib/packs/read";
import { practiceEmployees } from "@/lib/employees/practice";
import { requireUser } from "@/lib/auth/session";
import { appV4, designV6, moreLanguages, openingLineScreens, talkTrainingScreens, voicePickerScreens } from "@/lib/screens/flag";
import { offeredLangs } from "@/lib/languages";
import { readSpeaks } from "@/lib/talk-training/speaks-source";
import { readFacts } from "./speaks-facts";
import { saveSpeaksAction } from "./speaks-actions";
import { readOpeningLine } from "@/lib/opening-line/source";
import { currentAssistantName } from "@/lib/assistant/name";

import { sectionOf } from "@/components/v2/app/my-assistant/tabs";
import { renderMyAssistant } from "../../my-assistant/view";
import { menuTitle } from "../../menu-title";
import { practiceCallAction, resetTalkTrainingAction, saveTalkTrainingAction } from "../../talk-training-actions";

export const metadata = { title: `Train how it talks · ${BRAND_NAME}` };
// Per-user data from the API: never statically rendered or cached.
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/ai-team/training (AI team > Train how it talks; the Owner's): "How I talk to customers" on a page of its own (owner rule, 6 Nov: every menu item opens its own page; the panel left Settings > AI assistant, which
 * links here). C1's talk-training (docs/contracts/talk-training.md): the greeting, how to address people, the questions, the words never to say, answers to objections, good examples and the platform's rules read-only. A part the API cannot
 * read says so in plain words, never "Not available yet".
 */
export default async function TrainingPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/ai-team/training">) {
  const { tenantId } = await params;
  // design system v6 (owner, 18 Nov 2026): Train how it talks is the one place for Knowledge, Voice & tone, Rules and Practice, as sections (?section=); the older page below stays for a workspace without the design system
  if (designV6() && isCanonicalUuid(tenantId)) {
    const { section, from } = await searchParams;
    const page = await renderMyAssistant(tenantId, sectionOf(section));
    // opened from a team member's page ("Change" under What it says): the way back to it
    if (typeof from !== "string" || !isCanonicalUuid(from)) return page;
    return (
      <>
        <p data-part="training-back" className="mx-auto w-full max-w-[1200px] px-4 pt-4 md:px-8">
          <Link href={`/app/tenants/${tenantId}/jobs/${from}`} prefetch={false} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-ink underline underline-offset-4">
            {appT(await getLang())("jobs.job.says_back")}
          </Link>
        </p>
        {page}
      </>
    );
  }
  const user = await requireUser();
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
  const title = await menuTitle("train", lang, user.accessToken, tenantId);
  if (tenant.role !== "owner") return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={title} message={t("tt.owneronly")} />;
  // practice by voice (app v4, C1 #402): the Live talk socket of this workspace
  const voiceUrl = appV4() ? voiceSocketUrl(publicApiBase(), tenantId) : null;
  // the business type, for the greyed examples in the empty boxes (lib/examples); unknown = the default examples
  const trainingPack = talkTrainingScreens() ? ((await readPackCached(user.accessToken, tenantId).catch(() => null))?.packId ?? null) : null;
  const training = talkTrainingScreens() ? await getTalkTraining(user.accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  // "How your assistant speaks" (owner 11 Nov; C1's contract): one panel in place of "How to address customers"; made-up in the test mode (SPEAKS_PANEL_SCREENS=mock), C1's endpoint with `1`; null = not there
  const speaksRead = training ? await readSpeaks({ token: user.accessToken, tenantId }, await readFacts(user.accessToken, tenantId, user.id).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : { legacyAddress: null, packDefault: "friendly" as const, ownerName: null }))) : null;
  const speaks = speaksRead?.mode === "ok" ? { initial: speaksRead.data, demo: speaksRead.demo, save: saveSpeaksAction.bind(null, tenantId) } : null;
  // ONE voice picker (owner, 13 Nov 2026): the phone voice is chosen in Settings > AI assistant only; this page links there
  // the "mention that I'm an AI assistant" switch lives under the greeting now (owner 13 Nov 2026; C1 keeps the setting on PUT /opening-line)
  const opening = training && openingLineScreens() !== "off" ? await readOpeningLine({ token: user.accessToken, tenantId }).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null)) : null;
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={title} sub={t("tt.sub")} />
      <div className="mt-6 flex max-w-3xl flex-col gap-5">
        {appV4() && voicePickerScreens() !== "off" ? (
          <p className="text-base" data-part="voice-moved">
            {t("tt.caller.moved")}{" "}
            <Link href={`/app/tenants/${tenantId}/settings?section=assistant#voice`} className="font-semibold text-brand-text underline-offset-4 hover:underline">
              {t("tt.caller.link")}
            </Link>
          </p>
        ) : null}
        {training ? (
          <TalkTraining
            examples={examplesFor(trainingPack, ["never_promise", "ask_customer", "faq_question", "faq_answer"], lang)}
            greetingExamples={exampleByLang(trainingPack, "greeting", LANGS)}
            offered={offeredLangs(moreLanguages())}
            assistantName={currentAssistantName()}
            words={wordsFor(lang, ["tt.", "bv.end.", "sp.", "vt.intro.", "pr.", "vc.addr."], ["today.err.mfa.link", "ope.insert", "ope.preview", "ope.err.unknown", "ope.ai.label", "ope.ai.help", "ope.ai.ok"])}
            initial={training}
            langNames={CALL_LANG_NAMES}
            canEdit
            securityHref="/app/security"
            business={tenant.name}
            actions={{ save: saveTalkTrainingAction.bind(null, tenantId), reset: resetTalkTrainingAction.bind(null, tenantId) }}
            v4={appV4()}
            speaks={speaks}
            practice={appV4() ? practiceCallAction.bind(null, tenantId) : null}
            voice={voiceUrl ? { url: voiceUrl, tokenUrl: `/app/tenants/${tenantId}/ai-team/training/practice-token`, employees: await practiceEmployees(user.accessToken, tenantId) } : null}
          />
        ) : (
          <section className={surface} data-part="tt-unread">
            <p className="text-base text-muted">{t("tt.unread")}</p>
          </section>
        )}
      </div>
    </main>
  );
}
