import { crmOf, isTicket } from "@/lib/api/crm-oauth";
import { isCanonicalUuid } from "@/lib/api/crm";

/**
 * Where a sign-in at another tool (Zoho, Salesforce, HubSpot, Pipedrive, Google Calendar) lands the browser (the API's callbacks redirect there; unchanged): the Connectors page with `?crm=<type>&result=<word>&ticket=<id>`, or the Google
 * Calendar page with `?google_calendar=<word>`. The proxy sends such a visit to the SMALL standalone page `/connect/done` instead of the app frame (owner, 5 Dec 2026: the return tab showed the whole app with "Connecting…" on it; other products
 * show a small page). Only a known connector, a short closed word and a ticket of the right shape are carried over (anything else is dropped): the address of the standalone page is built from these, never from the visit as it came.
 * Pure: it only reads an address.
 */
export type ConnectReturn = { tenantId: string; query: URLSearchParams };
const WORD = /^[a-z_]{1,30}$/;

export function connectReturnOf(pathname: string, params: URLSearchParams): ConnectReturn | null {
  const path = /^\/app\/tenants\/([^/]+)\/(connectors|integrations\/google-calendar)\/?$/.exec(pathname);
  if (!path || !isCanonicalUuid(path[1])) return null;
  const query = new URLSearchParams({ t: path[1] });
  if (path[2] === "connectors") {
    const crm = params.get("crm");
    if (!crmOf(crm)) return null;
    query.set("crm", crm as string);
    const result = params.get("result");
    if (result && WORD.test(result)) query.set("result", result);
    const ticket = params.get("ticket");
    if (isTicket(ticket)) query.set("ticket", ticket);
    return { tenantId: path[1], query };
  }
  const result = params.get("google_calendar");
  if (result === null || !WORD.test(result)) return null;
  query.set("google_calendar", result);
  return { tenantId: path[1], query };
}
