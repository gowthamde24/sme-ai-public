import { notFound, redirect } from "next/navigation";

import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { ApiDownV2, BackLink, PageTop } from "@/components/v2/app/parts";
import { SendLogList } from "@/components/v2/app/send-on-request/SendLogList";
import { SendSettingsForm } from "@/components/v2/app/send-on-request/SendSettingsForm";
import { noteBox, pageH2, pageMain, surfaceFlat, warnBox } from "@/components/v2/app/ui";
import { makeT } from "@/components/v2/app/words";
import { BRAND_NAME } from "@/design/brand";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { settle } from "@/lib/api/part";
import { getSendLog, getSendSettings, type SendLog, type SendSettings, whatsappMissing } from "@/lib/api/send-on-request";
import { requireUser } from "@/lib/auth/session";
import { sendOnRequestScreens } from "@/lib/screens/flag";
import { SAMPLE_SEND_LOG, SAMPLE_SEND_SETTINGS } from "@/lib/send-on-request-sample";

import { saveSendOnRequestAction } from "./actions";

export const metadata = { title: `Send on request · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Send what the customer asks for on WhatsApp (C1's docs/contracts/send-on-request.md): the switches (Owner changes, Admin reads) and the log (Owner, Admin, Sales). Behind SEND_ON_REQUEST_SCREENS (off: not there);
 * `mock` draws made-up rows nothing can be changed in. While WhatsApp sending is not connected the page says that nothing is sent.
 */
export default async function SendOnRequestPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/integrations/whatsapp/send-on-request">) {
  const mode = sendOnRequestScreens();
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
  if (role === "viewer") notFound();
  const lang = await getLang();
  const words = wordsFor(lang, ["so.", "sor.call."]);
  const problemWords = wordsFor(lang, ["problem.", "apierr."]);
  const t = makeT(words);
  const manages = role === "owner" || role === "admin";
  const raw = (await searchParams).cursor;
  const cursor = typeof raw === "string" && /^[A-Za-z0-9_\-=.:+/]{1,500}$/.test(raw) ? raw : null;
  const base = `/app/tenants/${tenantId}`;
  let settings: Awaited<ReturnType<typeof settle<SendSettings>>> | null = null;
  let log: Awaited<ReturnType<typeof settle<SendLog>>>;
  try {
    if (manages) settings = await settle(async () => (mode === "mock" ? SAMPLE_SEND_SETTINGS : getSendSettings(user.accessToken, tenantId)));
    log = await settle(async () => (mode === "mock" ? SAMPLE_SEND_LOG : getSendLog(user.accessToken, tenantId, cursor)));
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  return (
    <main className={pageMain} lang={lang}>
      {manages ? <BackLink href={`${base}/integrations/whatsapp`} label={t("so.back")} /> : null}
      <PageTop title={t("so.title")} sub={t("so.sub")} />
      {mode === "mock" ? <p data-part="so-simulated" className={warnBox}>{t("so.simulated")}</p> : null}
      <p data-part="so-money" className={`${noteBox} font-bold`}>{t("so.money")}</p>
      {settings === null ? null : !settings.ok ? (
        <PartProblem kind={settings.kind} retryAfter={settings.retryAfter} words={problemWords} title={t("so.settings")} />
      ) : (
        <section aria-labelledby="so-set" className={`${surfaceFlat} mt-4`}>
          <h2 id="so-set" className={`${pageH2} mt-0`}>{t("so.settings")}</h2>
          {!whatsappMissing(settings.data) ? null : <p data-part="so-not-connected" className={`${warnBox} mt-0 mb-3`}>{t("so.not_connected")}</p>}
          <SendSettingsForm words={words} initial={settings.data} canChange={role === "owner"} base={base} save={mode === "on" ? saveSendOnRequestAction.bind(null, tenantId) : undefined} />
        </section>
      )}
      <section aria-labelledby="so-log">
        <h2 id="so-log" className={pageH2}>{t("so.log")}</h2>
        {!log.ok ? <PartProblem kind={log.kind} retryAfter={log.retryAfter} words={problemWords} title={t("so.log")} /> : <SendLogList log={log.data} base={base} lang={lang} t={t} cursor={cursor} path={`${base}/integrations/whatsapp/send-on-request`} />}
      </section>
    </main>
  );
}
