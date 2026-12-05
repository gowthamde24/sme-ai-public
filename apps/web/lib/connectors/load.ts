import { ApiAuthError } from "@/lib/api/client";
import { getCalendars, type CalendarsPage } from "@/lib/api/commerce-notify";
import { getPage, type ConnectorsPage } from "@/lib/api/crm-push";
import { getCalendarStatus, type CalendarStatus } from "@/lib/api/google-calendar";
import { SAMPLE_CALENDAR } from "@/lib/google-calendar-sample";
import { ApiRequestError } from "@/lib/api/client";
import { sampleData } from "@/lib/commerce-notify/sample";
import { SAMPLE_PAGE } from "@/lib/crm-push/sample";
import { crmPushScreens, googleCalendarScreens } from "@/lib/screens/flag";
import { cardsMode, sourcesApiFor } from "@/lib/sources/server";
import type { Card as LeadCard } from "@/lib/sources/types";

import { sections, type Group, type Sections } from "./unified";

export type Loaded = { sections: Sections; failed: Group[] };

/**
 * Reads the three families the old pages read, in parallel, and maps them to the page's sections. A family whose own switch is off (null, a 404) is simply not there; a family that could not be read is named in `failed`
 * so the page says so for that part only. Only a sign-in problem is thrown (the page sends the person to the login page).
 */
export async function loadSections(token: string, tenantId: string): Promise<Loaded> {
  const failed: Group[] = [];
  const leads = async (): Promise<LeadCard[] | null> => {
    const mode = cardsMode();
    const api = mode === "off" ? null : sourcesApiFor(mode, token, tenantId);
    if (!api) return null;
    const done = await api.cards();
    if (done.ok) return done.data;
    failed.push("in");
    return null;
  };
  const results = async (): Promise<ConnectorsPage | null> => {
    const mode = crmPushScreens();
    if (mode === "off") return null;
    if (mode === "mock") return SAMPLE_PAGE;
    try {
      return await getPage(token, tenantId);
    } catch (error) {
      if (error instanceof ApiAuthError) throw error;
      if (!(error instanceof ApiRequestError && error.status === 404)) failed.push("out");
      return null;
    }
  };
  const calendars = async (): Promise<CalendarsPage | null> => {
    const mode = crmPushScreens();
    if (mode === "off") return null;
    if (mode === "mock") return sampleData().calendars;
    try {
      return await getCalendars(token, tenantId);
    } catch (error) {
      if (error instanceof ApiAuthError) throw error;
      failed.push("cal");
      return null;
    }
  };
  // Google Calendar has its own status (its own switch); a part that cannot be read leaves that one row out
  const google = async (): Promise<CalendarStatus | null> => {
    const mode = googleCalendarScreens();
    if (mode === "off") return null;
    if (mode === "mock") return SAMPLE_CALENDAR;
    try {
      return await getCalendarStatus(token, tenantId);
    } catch (error) {
      if (error instanceof ApiAuthError) throw error;
      return null;
    }
  };
  const [l, r, c, g] = await Promise.all([leads(), results(), calendars(), google()]);
  return { sections: sections({ leads: l, results: r, calendars: c, google: g }), failed };
}
