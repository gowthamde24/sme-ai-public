import { notFound, redirect } from "next/navigation";

import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { ApiDownV2, BackLink, PageTop } from "@/components/v2/app/parts";
import { pageMain, warnBox } from "@/components/v2/app/ui";
import { WaChooser } from "@/components/v2/app/wa-providers/WaChooser";
import { WaProviders } from "@/components/v2/app/wa-providers/WaProviders";
import { makeT } from "@/components/v2/app/words";
import { BRAND_NAME } from "@/design/brand";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { settle } from "@/lib/api/part";
import { getWaProviders, type ProviderRow } from "@/lib/api/wa-providers";
import { requireUser } from "@/lib/auth/session";
import { waProviderScreens } from "@/lib/screens/flag";
import { SAMPLE_PROVIDERS } from "@/lib/wa-providers-sample";

import { checklistAction, connectProviderAction, disconnectProviderAction, testProviderAction } from "./actions";

export const metadata = { title: `WhatsApp providers · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Connect a shop's Interakt or AiSensy account (C1's docs/contracts/wa-provider-connectors.md): templates only, the provider bills the shop. Owner and Admin read, the Owner changes (second factor). Behind WA_PROVIDER_SCREENS (off: not there);
 * `mock` draws made-up providers nothing can change. The key is written once and never shown back.
 */
export default async function WaProvidersPage({ params }: PageProps<"/app/tenants/[tenantId]/integrations/whatsapp/providers">) {
  const mode = waProviderScreens();
  const user = await requireUser();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId) || mode === "off") notFound();
  let role;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  if (role !== "owner" && role !== "admin") notFound();
  const lang = await getLang();
  const words = wordsFor(lang, ["wp.", "wa.ch.", "crm.setup."]);
  const problemWords = wordsFor(lang, ["problem.", "apierr."]);
  const t = makeT(words);
  let rows: Awaited<ReturnType<typeof settle<ProviderRow[]>>>;
  try {
    rows = await settle(async () => (mode === "mock" ? SAMPLE_PROVIDERS : getWaProviders(user.accessToken, tenantId)));
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  const actions =
    mode === "on" && role === "owner"
      ? { connect: connectProviderAction.bind(null, tenantId), test: testProviderAction.bind(null, tenantId), disconnect: disconnectProviderAction.bind(null, tenantId), checklist: checklistAction.bind(null, tenantId) }
      : undefined;
  return (
    <main className={pageMain} lang={lang}>
      <BackLink href={`/app/tenants/${tenantId}/integrations/whatsapp`} label={t("wp.back")} />
      <PageTop title={t("wp.title")} sub={t("wp.sub")} />
      {mode === "mock" ? <p data-part="wp-simulated" className={warnBox}>{t("wp.simulated")}</p> : null}
      <div className="mt-5 flex flex-col gap-5">
        <WaChooser words={words} />
      </div>
      {!rows.ok ? <PartProblem kind={rows.kind} retryAfter={rows.retryAfter} words={problemWords} title={t("wp.title")} /> : <WaProviders words={words} rows={rows.data} isOwner={role === "owner"} actions={actions} />}
    </main>
  );
}
