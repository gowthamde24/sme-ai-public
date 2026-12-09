import { authLang } from "@/i18n/auth";
import { ApiAuthError } from "@/lib/api/client";
import { getCalendars, type CalendarsPage } from "@/lib/api/commerce-notify";
import { getPage, type ConnectorsPage } from "@/lib/api/crm-push";
import { getCalendarStatus, type CalendarStatus } from "@/lib/api/google-calendar";
import { SAMPLE_CALENDAR } from "@/lib/google-calendar-sample";
import { ApiRequestError } from "@/lib/api/client";
import { sampleData } from "@/lib/commerce-notify/sample";
import { SAMPLE_PAGE } from "@/lib/crm-push/sample";
import { listEndpoints } from "@/lib/api/webhooks-out";
import { crmPushScreens, developerKeysScreens, googleCalendarScreens } from "@/lib/screens/flag";
import { cardsMode, sourcesApiFor } from "@/lib/sources/server";
import type { Card as LeadCard } from "@/lib/sources/types";

import { sections, type Group, type Sections } from "./unified";

export type Loaded = { sections: Sections; failed: Group[]; /** Calendly's and Cal.com's connections as the API gave them (their card opens in the panel) */ calendars: CalendarsPage | null; /** the connectors page as the API gave it (the cards of the tools you send results to, which the side panel of the Connect page opens one at a time); null when that family is off or could not be read */ results: ConnectorsPage | null; /** the lead-source cards as the API gave them (a lead source that has no step screen of its own opens its card in the side panel); null when that family is off or could not be read */ leads: LeadCard[] | null };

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
      return await getPage(token, tenantId, await authLang());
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
  // web addresses (Zapier, Make, your own server): only where the Developers pages are on and the API has them (a 404 = none); a part that cannot be read leaves that one row out
  const webhooks = async (): Promise<{ count: number } | null> => {
    if (developerKeysScreens() === "off") return null;
    try {
      return { count: (await listEndpoints(token, tenantId)).length };
    } catch (error) {
      if (error instanceof ApiAuthError) throw error;
      return null;
    }
  };
  const [l, r, c, g, w] = await Promise.all([leads(), results(), calendars(), google(), webhooks()]);
  return { sections: sections({ leads: l, results: r, calendars: c, google: g, webhooks: w, whatsappSetup: true }), failed, results: r, leads: l, calendars: c };
}
