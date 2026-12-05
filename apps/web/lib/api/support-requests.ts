import { ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bool, iso, list, oneOf, optIso, rec, uuid } from "./shape";

/**
 * "Have us set it up" (C1's docs/contracts/support-requests.md, 5 Dec 2026): the shop's Owner or Admin asks our team to connect a tool for them. `POST support/requests {tool, note?}` makes ONE request (a ticket in our admin queue; nothing is
 * sent to the shop, no message goes out); `GET support/requests` lists the workspace's own (state open or done: never the note). SERVER ONLY. The API answers 404 while its switch is off: the card then keeps the plain support chat link.
 */
/** The tools a request may name (the API's closed list: the Connectors page's ids without their in/out prefix). */
export const SUPPORT_TOOLS = ["website", "missed_calls", "meta", "click_to_whatsapp", "indiamart", "email_forward", "google_ads", "sheets", "files", "whatsapp", "hubspot", "zoho_crm", "leadsquared", "selldo", "pipedrive", "freshsales", "kylas", "bitrix24", "salesforce", "google_sheets", "airtable", "notion", "google_calendar", "calendly", "calcom", "outlook", "google_contacts", "webhooks", "developer_api"] as const;
export type SupportTool = (typeof SUPPORT_TOOLS)[number];
/** The page's own ids that are not the API's word for the same tool. */
const PAGE_TO_TOOL: Record<string, SupportTool> = { sheet: "sheets", form: "website", facebook: "meta", portals: "email_forward", click_whatsapp: "click_to_whatsapp", web_address: "webhooks", webhook: "webhooks" };
/** A tool's API word from a card's or row's id (`out-hubspot` and `hubspot` alike), or null when it is not on the list. */
export function supportToolOf(key: string): SupportTool | null {
  const id = key.replace(/^(in|out|cal)[:-]/, "");
  const mapped = Object.hasOwn(PAGE_TO_TOOL, id) ? PAGE_TO_TOOL[id] : id;
  return (SUPPORT_TOOLS as readonly string[]).includes(mapped) ? (mapped as SupportTool) : null;
}

export type SupportRequest = { id: string; tool: SupportTool; state: "open" | "done"; createdAt: string; closedAt: string | null };
export function parseRequest(raw: unknown): SupportRequest {
  const x = rec(raw, "support request");
  return { id: uuid(x.id, "id"), tool: oneOf(x.tool, SUPPORT_TOOLS, "tool"), state: oneOf(x.state, ["open", "done"] as const, "state"), createdAt: iso(x.created_at, "created_at"), closedAt: optIso(x.closed_at, "closed_at") };
}
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/support/requests`;
};
/** `exists: true` = that tool already had an open request: nothing new was made. */
export type Created = { request: SupportRequest; exists: boolean };
export async function createSupportRequest(token: string, tenantId: string, input: { tool: SupportTool; note?: string }): Promise<Created> {
  const x = rec(await apiRequest(base(tenantId), token, { method: "POST", body: JSON.stringify({ tool: input.tool, ...(input.note ? { note: input.note } : {}) }) }), "support request");
  return { request: parseRequest(x.request), exists: x.exists === true && bool(x.exists, "exists") };
}
export async function listSupportRequests(token: string, tenantId: string): Promise<SupportRequest[]> {
  const x = rec(await apiRequest(base(tenantId), token), "support requests");
  return list(x.items, "items", 50).map(parseRequest);
}
/** The state of each tool's request for the cards: the newest request of each tool decides; `null` when the API does not have the feature (404): the cards keep the plain chat link. A failure that is not a 404 is also `null` (never a broken card). */
export async function readSetupState(token: string, tenantId: string): Promise<Partial<Record<SupportTool, "open" | "done">> | null> {
  try {
    const out: Partial<Record<SupportTool, "open" | "done">> = {};
    for (const r of [...(await listSupportRequests(token, tenantId))].reverse()) out[r.tool] = r.state; // newest last: it wins
    return out;
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return null;
    return null;
  }
}
