import { notFound, redirect } from "next/navigation";

import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { GoogleCalendar } from "@/components/v2/app/google-calendar/GoogleCalendar";
import { ApiDownV2, BackLink, PageTop } from "@/components/v2/app/parts";
import { pageMain, warnBox } from "@/components/v2/app/ui";
import { makeT } from "@/components/v2/app/words";
import { BRAND_NAME } from "@/design/brand";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { settle } from "@/lib/api/part";
import { CAL_RESULTS, getCalendarStatus, type CalendarStatus, type CalResult } from "@/lib/api/google-calendar";
import { requireUser } from "@/lib/auth/session";
import { googleCalendarScreens } from "@/lib/screens/flag";
import { SAMPLE_CALENDAR } from "@/lib/google-calendar-sample";

import { connectCalendarAction, disconnectCalendarAction, saveCalendarSettingsAction, syncCalendarAction } from "./actions";

export const metadata = { title: `Google Calendar · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Settings > Integrations > Google Calendar (C1's docs/contracts/google-calendar.md): status, Connect / Connect again, the two switches, Sync now, Disconnect and the last-synced line. Every member reads; the Owner changes (Admin may press Sync now).
 * Behind GOOGLE_CALENDAR_SCREENS (off: not there). The browser comes back from Google to `?google_calendar=<result>`: one plain sentence says how it went. Until the owner makes the OAuth client the API says `configured: false` and the page says so.
 */
export default async function GoogleCalendarPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/integrations/google-calendar">) {
  const mode = googleCalendarScreens();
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
  const words = wordsFor(lang, ["gcal.", "crm.oauth."]);
  const problemWords = wordsFor(lang, ["problem.", "apierr."]);
  const t = makeT(words);
  const raw = (await searchParams).google_calendar;
  const result: CalResult | null = typeof raw === "string" && (CAL_RESULTS as readonly string[]).includes(raw) ? (raw as CalResult) : null;
  let status: Awaited<ReturnType<typeof settle<CalendarStatus>>>;
  try {
    status = await settle(async () => (mode === "mock" ? SAMPLE_CALENDAR : getCalendarStatus(user.accessToken, tenantId)));
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  const actions =
    mode === "on" && (role === "owner" || role === "admin")
      ? { connect: connectCalendarAction.bind(null, tenantId), save: saveCalendarSettingsAction.bind(null, tenantId), sync: syncCalendarAction.bind(null, tenantId), disconnect: disconnectCalendarAction.bind(null, tenantId) }
      : undefined;
  return (
    <main className={pageMain} lang={lang}>
      <BackLink href={`/app/tenants/${tenantId}/integrations`} label={t("gcal.back")} />
      <PageTop title={t("gcal.title")} sub={t("gcal.sub")} />
      {mode === "mock" ? <p data-part="gcal-simulated" className={warnBox}>{t("gcal.simulated")}</p> : null}
      {!status.ok ? <PartProblem kind={status.kind} retryAfter={status.retryAfter} words={problemWords} title={t("gcal.title")} /> : <GoogleCalendar words={words} status={status.data} result={result} isOwner={role === "owner"} actions={actions} lang={lang} />}
    </main>
  );
}
