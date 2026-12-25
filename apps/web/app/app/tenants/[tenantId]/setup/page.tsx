import { notFound, redirect } from "next/navigation";

import { doorNote } from "@/components/v2/app/door/DoorNote";
import { ApiDownV2 } from "@/components/v2/app/parts";
import { GuidedSetup } from "@/components/v2/app/setup/GuidedSetup";
import { ONEGO_WORDS } from "@/components/v2/app/setup/onego/logic";
import { OneGoEntry } from "@/components/v2/app/setup/onego/OneGoEntry";
import { STEP_IDS, stepsOf, type StepId } from "@/components/v2/app/setup/guided-steps";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { readKnows } from "@/lib/api/assistant-knows";
import { neverIdeasByLang } from "@/lib/examples/never-ideas";
import { requireUser } from "@/lib/auth/session";
import { readPackCached } from "@/lib/packs/read";

import { markSetupAction } from "../setup-actions";
import { setupActionsFor } from "../setup-bind";
import { setupConfirmAction, setupDraftAction, setupKnowsAction } from "../setup-draft-actions";
import { readSetupProgress } from "../setup-progress";
import { readSetupFacts } from "../setup-data";
import { setupWords } from "../setup-words";

export const metadata = { title: `Set up · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Where a question of Today's checklist (`?q=`) goes when this workspace's setup does not ask it (an Admin has no address or never-say question; a read that failed leaves a question out): the page that has always
 * held it, never a dead end.
 */
const ELSEWHERE: Partial<Record<StepId, string>> = {
  name: "/settings?section=business",
  address: "/settings?section=business",
  hours: "/settings?section=business",
  sell: "/what-you-sell",
  prices: "/what-you-sell",
  saree: "/catalogue",
  promises: "/ai-team/training?section=rules",
  callback: "/ai-team/training?section=voice",
};

/**
 * /app/tenants/[tenantId]/setup (guided setup v1, owner 22 Dec 2026): ONE place where a first-time shop owner answers one plain question at a time (name and town, address, open days and hours, what they sell
 * and its prices, what the assistant must never promise, one test question), each saved through the API its own screen already uses, each skippable. The same wizard as the first-run setup on Today, for every
 * business type and every look of Today. Owner and Admin only (the address question is the Owner's); anyone else goes back to Today.
 */
export default async function SetupRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/setup">) {
  const { tenantId } = await params;
  const { q: rawQ } = await searchParams;
  if (!isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  const base = `/app/tenants/${tenantId}`;
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  if (tenant.role !== "owner" && tenant.role !== "admin") redirect(base);
  const lang = await getLang();
  // is there a draft for "talk once, confirm"? The assistant's own list says so (C1 #1709: knows `setup_draft: true`); a knows answer WITHOUT it = an older API = no start.
  // Asked beside the facts, at most 1.5 s: a failed, unreadable or slow read is "unknown" and keeps the start; a draft that then answers 404 still takes it away (draftRefusalOf)
  const draftThere = Promise.race([readKnows(user.accessToken, tenantId).then((k) => k === null || k.setupDraft === true, () => true), new Promise<boolean>((resolve) => setTimeout(() => resolve(true), 1500))]);
  const doorAsked = doorNote({ token: user.accessToken, tenantId, role: tenant.role, lang }); // the four ticks, for the last screen (never throws)
  let facts;
  try {
    facts = await readSetupFacts(user.accessToken, tenantId, tenant.name, { role: tenant.role, lang });
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  // the ready "never say" phrases of the guided question 6: the business type's own, in the shop's calling languages (the registry gives the type; nothing here names one). Only the Owner has that question.
  if (facts.talk) {
    const pack = await readPackCached(user.accessToken, tenantId).catch((error) => {
      if (error instanceof ApiAuthError) redirect("/login");
      return null;
    });
    facts = { ...facts, neverIdeas: neverIdeasByLang(pack?.packId ?? null, facts.profile?.languages ?? [], lang) };
  }
  // `?q=<step id>` (Today's checklist): open that question; one this workspace does not ask goes to the page that holds it
  const asked = typeof rawQ === "string" ? (STEP_IDS as readonly string[]).find((s) => s === rawQ) as StepId | undefined : undefined;
  const steps = stepsOf(facts);
  // a textile shop's "what you sell" is the saree step
  const q = asked === "sell" && !steps.includes("sell") && steps.includes("saree") ? "saree" : asked;
  if (q && !steps.includes(q) && ELSEWHERE[q]) redirect(`${base}${ELSEWHERE[q]}`);
  const progress = await readSetupProgress(tenantId);
  // the "one go" start on the first screen, above the step-by-step questions (which stay as they are); not offered when the API has no draft
  const start = (await draftThere) ? (
    <OneGoEntry
      tenantId={tenantId}
      base={base}
      lang={lang}
      words={wordsFor(lang, ONEGO_WORDS)}
      actions={{ draft: setupDraftAction.bind(null, tenantId), confirm: setupConfirmAction.bind(null, tenantId), knows: setupKnowsAction.bind(null, tenantId) }}
      profile={facts.profile ? { name: facts.profile.name, town: facts.profile.town } : null}
      hasCatalogue={facts.sell?.catalogue === true}
      owner={tenant.role === "owner"}
    />
  ) : null;
  return (
    <main className={pageMain} lang={lang}>
      <GuidedSetup tenantId={tenantId} base={base} lang={lang} facts={facts} words={setupWords(lang)} actions={setupActionsFor(tenantId)} q={q && steps.includes(q) ? q : null} progress={progress} mark={markSetupAction.bind(null, tenantId)} start={start} door={await doorAsked} />
    </main>
  );
}
