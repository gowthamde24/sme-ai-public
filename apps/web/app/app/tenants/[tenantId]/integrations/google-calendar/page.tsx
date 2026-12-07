import { notFound, redirect } from "next/navigation";

import { ApiDownV2, BackLink, PageTop } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { partsWords } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { CAL_RESULTS, type CalResult } from "@/lib/api/google-calendar";
import { requireUser } from "@/lib/auth/session";
import { connectV2Screens, googleCalendarScreens } from "@/lib/screens/flag";

import { calendarContent } from "../../calendar-content";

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
  // CONNECT_V2_SCREENS: the calendar's settings are in the side panel of "Connect your tools" now: this old address opens them there (the way back from Google reaches the small /connect/done page first)
  if (connectV2Screens()) redirect(`/app/tenants/${tenantId}/lead-sources?tool=google_calendar`);
  const raw = (await searchParams).google_calendar;
  const result: CalResult | null = typeof raw === "string" && (CAL_RESULTS as readonly string[]).includes(raw) ? (raw as CalResult) : null;
  let content;
  try {
    content = await calendarContent({ tenantId, token: user.accessToken, role, lang, result });
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  if (!content) notFound();
  return (
    <main className={pageMain} lang={lang}>
      <BackLink href={`/app/tenants/${tenantId}/integrations`} label={content.back} />
      <PageTop title={content.title} sub={content.sub} />
      {content.body}
    </main>
  );
}
