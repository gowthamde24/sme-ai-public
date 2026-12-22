import { notFound, redirect } from "next/navigation";

import { GuidedSetup } from "@/components/v2/app/setup/GuidedSetup";
import { STEP_IDS, stepsOf, type StepId } from "@/components/v2/app/setup/guided-steps";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";

import { markSetupAction } from "../setup-actions";
import { setupActionsFor } from "../setup-bind";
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
    notFound();
  }
  if (tenant.role !== "owner" && tenant.role !== "admin") redirect(base);
  const lang = await getLang();
  let facts;
  try {
    facts = await readSetupFacts(user.accessToken, tenantId, tenant.name, { role: tenant.role, lang });
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    throw error;
  }
  // `?q=<step id>` (Today's checklist): open that question; one this workspace does not ask goes to the page that holds it
  const asked = typeof rawQ === "string" ? (STEP_IDS as readonly string[]).find((s) => s === rawQ) as StepId | undefined : undefined;
  const steps = stepsOf(facts);
  // a textile shop's "what you sell" is the saree step
  const q = asked === "sell" && !steps.includes("sell") && steps.includes("saree") ? "saree" : asked;
  if (q && !steps.includes(q) && ELSEWHERE[q]) redirect(`${base}${ELSEWHERE[q]}`);
  const progress = await readSetupProgress(tenantId);
  return (
    <main className={pageMain} lang={lang}>
      <GuidedSetup tenantId={tenantId} base={base} lang={lang} facts={facts} words={setupWords(lang)} actions={setupActionsFor(tenantId)} q={q && steps.includes(q) ? q : null} progress={progress} mark={markSetupAction.bind(null, tenantId)} /* start={<OneGoStart ... />}: the "one go" first screen (components/v2/app/setup/onego/, another track) mounts here, on the first step */ />
    </main>
  );
}
