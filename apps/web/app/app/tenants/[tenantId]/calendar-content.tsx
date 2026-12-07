import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { GoogleCalendar } from "@/components/v2/app/google-calendar/GoogleCalendar";
import { warnBox } from "@/components/v2/app/ui";
import { makeT } from "@/components/v2/app/words";
import { wordsFor } from "@/i18n/app-words";
import { ApiAuthError } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { getCalendarStatus, type CalendarStatus, type CalResult } from "@/lib/api/google-calendar";
import { settle } from "@/lib/api/part";
import { SAMPLE_CALENDAR } from "@/lib/google-calendar-sample";
import { googleCalendarScreens } from "@/lib/screens/flag";
import type { Lang } from "@/i18n/lang";

import { connectCalendarAction, disconnectCalendarAction, saveCalendarSettingsAction, syncCalendarAction } from "./integrations/google-calendar/actions";

/**
 * What Google Calendar's settings are made of (status, Connect / Connect again, the two switches, Sync now, Disconnect, the last-synced line): ONE function so the page of the calendar and the side panel of the Connect page show exactly the same thing. Null when
 * the screens are off. An ApiAuthError is thrown to the caller (it sends the person to sign in again).
 */
export async function calendarContent({ tenantId, token, role, lang, result }: { tenantId: string; token: string; role: string; lang: Lang; result: CalResult | null }) {
  const mode = googleCalendarScreens();
  if (mode === "off") return null;
  const words = wordsFor(lang, ["gcal.", "crm.oauth."]);
  const problemWords = wordsFor(lang, ["problem.", "apierr."]);
  const t = makeT(words);
  let status: Awaited<ReturnType<typeof settle<CalendarStatus>>>;
  try {
    status = await settle(async () => (mode === "mock" ? SAMPLE_CALENDAR : getCalendarStatus(token, tenantId)));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    escalate(error);
    throw error;
  }
  const actions =
    mode === "on" && (role === "owner" || role === "admin")
      ? { connect: connectCalendarAction.bind(null, tenantId), save: saveCalendarSettingsAction.bind(null, tenantId), sync: syncCalendarAction.bind(null, tenantId), disconnect: disconnectCalendarAction.bind(null, tenantId) }
      : undefined;
  const body = (
    <>
      {mode === "mock" ? (
        <p data-part="gcal-simulated" className={warnBox}>
          {t("gcal.simulated")}
        </p>
      ) : null}
      {!status.ok ? <PartProblem kind={status.kind} retryAfter={status.retryAfter} words={problemWords} title={t("gcal.title")} /> : <GoogleCalendar words={words} status={status.data} result={result} isOwner={role === "owner"} actions={actions} lang={lang} />}
    </>
  );
  return { body, title: t("gcal.title"), sub: t("gcal.sub"), back: t("gcal.back") };
}
