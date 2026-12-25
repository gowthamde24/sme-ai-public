import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseVisit, type Visit } from "./visits";

/**
 * "Book this visit" (C1, 22 Dec 2026; services/ai-api/app/telephony/routes.py):
 *
 *   POST /v1/tenants/{t}/calls/{call_id}/book-visit {date: "YYYY-MM-DD", slot_start: "HH:MM", name?}   Owner, Admin, Sales
 *   -> 200 {visit (the shape of GET /visits items), lead_id, contact_id, replayed, contact_existed}
 *
 * ONE press finds or makes the contact and the lead from the number kept for the call and books the visit (it starts `booked`). Nothing is sent to the caller. The same press again replays.
 * A number that belongs to a customer keeps the customer's saved name (a typed name never overwrites it). Refusals: 409 test_call | no_number | do_not_call | already_booked | visit_cancelled | call_state and the
 * visit's own codes (slot_full, shop_closed, slot_invalid, date_past, visit_state, customer_erased); 404 for an unknown or outgoing call (or an API without the route); 403 for a role that may not book.
 */
export type BookFromCallIn = { date: string; slot: string; name: string | null; sendConfirmation?: boolean };
/** `contactExisted` (C1 #1709): true = the number matched a contact the workspace already had, false = this press made it, null = the API could not read it, undefined = an older API without the field (the screen keeps its own inference for null and undefined). */
export type BookFromCallOut = { visit: Visit; leadId: string; contactId: string; replayed: boolean; contactExisted?: boolean | null };

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const SLOT = /^([01]\d|2[0-3]):[0-5]\d$/;

/** The body sent: `name` only when one was typed (trimmed, at most 120 characters, as the API allows). */
export function bookFromCallBody(input: BookFromCallIn): Record<string, string | boolean> {
  if (!DAY.test(input.date) || !SLOT.test(input.slot)) throw new ApiContractError("date");
  const name = (input.name ?? "").trim().replace(/\s+/g, " ").slice(0, 120);
  return { date: input.date, slot_start: input.slot, ...(name ? { name } : {}), ...(input.sendConfirmation === undefined ? {} : { send_confirmation: input.sendConfirmation }) };
}

export function parseBookFromCall(json: unknown): BookFromCallOut {
  if (typeof json !== "object" || json === null || Array.isArray(json)) throw new ApiContractError("Unexpected book-visit body.");
  const r = json as Record<string, unknown>;
  if (typeof r.lead_id !== "string" || !isCanonicalUuid(r.lead_id) || typeof r.contact_id !== "string" || !isCanonicalUuid(r.contact_id)) throw new ApiContractError("Unexpected book-visit body.");
  // contact_existed: read tolerantly (a value of another type is the same as null: never a guess, never a failed booking)
  const existed = !("contact_existed" in r) ? undefined : typeof r.contact_existed === "boolean" ? r.contact_existed : null;
  return { visit: parseVisit(r.visit), leadId: r.lead_id, contactId: r.contact_id, replayed: r.replayed === true, ...(existed !== undefined ? { contactExisted: existed } : {}) };
}

export async function bookVisitFromCall(token: string, tenantId: string, callId: string, input: BookFromCallIn): Promise<BookFromCallOut> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId)) throw new ApiContractError("id");
  const json = await apiRequest(`/v1/tenants/${tenantId}/calls/${callId}/book-visit`, token, { method: "POST", body: JSON.stringify(bookFromCallBody(input)) });
  return parseBookFromCall(json);
}
