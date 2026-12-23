import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseVisit, type Visit } from "./visits";

/**
 * "Book this visit" (C1, 22 Dec 2026; services/ai-api/app/telephony/routes.py):
 *
 *   POST /v1/tenants/{t}/calls/{call_id}/book-visit {date: "YYYY-MM-DD", slot_start: "HH:MM", name?}   Owner, Admin, Sales
 *   -> 200 {visit (the shape of GET /visits items), lead_id, contact_id, replayed}
 *
 * ONE press finds or makes the contact and the lead from the number kept for the call and books the visit (it starts `booked`). Nothing is sent to the caller. The same press again replays.
 * A number that belongs to a customer keeps the customer's saved name (a typed name never overwrites it). Refusals: 409 test_call | no_number | do_not_call | already_booked | visit_cancelled | call_state and the
 * visit's own codes (slot_full, shop_closed, slot_invalid, date_past, visit_state, customer_erased); 404 for an unknown or outgoing call (or an API without the route); 403 for a role that may not book.
 */
export type BookFromCallIn = { date: string; slot: string; name: string | null };
export type BookFromCallOut = { visit: Visit; leadId: string; contactId: string; replayed: boolean };

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const SLOT = /^([01]\d|2[0-3]):[0-5]\d$/;

/** The body sent: `name` only when one was typed (trimmed, at most 120 characters, as the API allows). */
export function bookFromCallBody(input: BookFromCallIn): Record<string, string> {
  if (!DAY.test(input.date) || !SLOT.test(input.slot)) throw new ApiContractError("date");
  const name = (input.name ?? "").trim().replace(/\s+/g, " ").slice(0, 120);
  return { date: input.date, slot_start: input.slot, ...(name ? { name } : {}) };
}

export function parseBookFromCall(json: unknown): BookFromCallOut {
  if (typeof json !== "object" || json === null || Array.isArray(json)) throw new ApiContractError("Unexpected book-visit body.");
  const r = json as Record<string, unknown>;
  if (typeof r.lead_id !== "string" || !isCanonicalUuid(r.lead_id) || typeof r.contact_id !== "string" || !isCanonicalUuid(r.contact_id)) throw new ApiContractError("Unexpected book-visit body.");
  return { visit: parseVisit(r.visit), leadId: r.lead_id, contactId: r.contact_id, replayed: r.replayed === true };
}

export async function bookVisitFromCall(token: string, tenantId: string, callId: string, input: BookFromCallIn): Promise<BookFromCallOut> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId)) throw new ApiContractError("id");
  const json = await apiRequest(`/v1/tenants/${tenantId}/calls/${callId}/book-visit`, token, { method: "POST", body: JSON.stringify(bookFromCallBody(input)) });
  return parseBookFromCall(json);
}
