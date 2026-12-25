import { ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * `GET /visits/confirmation?lead_id= | call_id= | visit_id=` (25 Dec 2026): will this customer get the WhatsApp confirmation? Asked before a booking is saved. A 404 = the API has the feature switched off
 * (VISIT_CONFIRM_WHATSAPP) or does not know it: `null`, and no screen says a word about it.
 */
export const CONFIRMATION_REASONS = ["not_connected", "automatic_sending_off", "no_mobile", "stopped", "not_customer", "not_confirmed", "no_permission", "other_number", "first_message_not_approved", "advance"] as const;
export type ConfirmationReason = (typeof CONFIRMATION_REASONS)[number];
export type VisitConfirmation = {
  willSend: boolean;
  /** why none goes out, when the screen has a sentence for it */
  reason: ConfirmationReason | null;
  /** the box's first state: the business's setting */
  ticked: boolean;
  when: "now" | "morning" | "done" | null;
};
export type ConfirmationOf = { leadId: string } | { callId: string } | { visitId: string };

export function parseVisitConfirmation(json: unknown): VisitConfirmation {
  const r = json as Record<string, unknown> | null;
  if (typeof r !== "object" || r === null || typeof r.will_send !== "boolean" || typeof r.ticked !== "boolean") throw new ApiContractError("Unexpected visit confirmation body.");
  return {
    willSend: r.will_send,
    reason: CONFIRMATION_REASONS.find((x) => x === r.reason) ?? null,
    ticked: r.ticked,
    when: r.when === "now" || r.when === "morning" || r.when === "done" ? r.when : null,
  };
}

const NAMES = { leadId: "lead_id", callId: "call_id", visitId: "visit_id" } as const;

export async function getVisitConfirmation(token: string, tenantId: string, of: ConfirmationOf): Promise<VisitConfirmation | null> {
  const [name, id] = Object.entries(of)[0] as [keyof typeof NAMES, string];
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(id) || !(name in NAMES)) throw new ApiContractError("id");
  try {
    return parseVisitConfirmation(await apiRequest(`/v1/tenants/${tenantId}/visits/confirmation?${NAMES[name]}=${id}`, token));
  } catch (error) {
    if (error instanceof ApiRequestError && (error.status === 404 || error.status === 405)) return null;
    throw error;
  }
}

/** Is the feature switched on at the API? Asked without an id: 422 = it is there (and wants one), 404 = it is not. Anything else reads as off: the page then says what it said before. */
export async function visitConfirmationsOn(token: string, tenantId: string): Promise<boolean> {
  if (!isCanonicalUuid(tenantId)) return false;
  try {
    await apiRequest(`/v1/tenants/${tenantId}/visits/confirmation`, token);
    return false;
  } catch (error) {
    return error instanceof ApiRequestError && error.status === 422;
  }
}
