import { crmOf, isTicket, type OauthCrm } from "@/lib/api/crm-oauth";

/**
 * What the Connectors page reads when Zoho's or Salesforce's sign-in sends the browser back (C1's docs/contracts/crm-push.md): `?crm=<type>&result=<word>&ticket=<id>`. Whatever is in the address is whatever anybody typed: only a
 * known connector and a known word are read, and a ticket is kept ONLY with `ready` and only when it has the shape of one (no secret is ever in the address; the ticket is a one-time key the API checks again for the same person).
 * Nothing here is a link or text to draw.
 */
type Params = Record<string, string | string[] | undefined>;
const first = (v: string | string[] | undefined): string | undefined => (Array.isArray(v) ? v[0] : v);

export const CRM_RESULTS = ["ready", "denied", "expired", "error", "invalid"] as const;
export type CrmResult = (typeof CRM_RESULTS)[number];
export type CrmReturn = { connector: OauthCrm; result: CrmResult; ticket: string | null };
/** `null` when the address carries no `crm` word of ours (a normal visit, or another connector's own return). A result that is not one of ours reads as `invalid`; `ready` with no usable ticket is nothing to save, so it is `invalid` too. */
export function readCrmReturn(params: Params): CrmReturn | null {
  const connector = crmOf(first(params.crm));
  if (!connector) return null;
  const word = first(params.result);
  const result: CrmResult = (CRM_RESULTS as readonly string[]).includes(word ?? "") ? (word as CrmResult) : "invalid";
  const ticket = first(params.ticket);
  if (result === "ready") return isTicket(ticket) ? { connector, result, ticket } : { connector, result: "invalid", ticket: null };
  return { connector, result, ticket: null };
}
