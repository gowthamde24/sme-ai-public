import { parseContacts, type ContactRequest } from "./contacts";
import { parseEarlyAccess, type EarlyAccessPage } from "./early-access";
import { apiRequest } from "@/lib/api/client";
import { type CreditNoteDone, type InvoiceKind, type PaymentsChecked, type Register, parseCreditNote, parsePaymentsChecked, parseRegister } from "./invoices";

import { type AccessAsk, type AccessGrant, type BusinessList, type BusinessRow, type GoodwillResult, type Overview, type SearchResults, type StaffMe, type SupportView, type TicketList, type TicketStatus, type TicketThread, type Unmasked, parseAccess, parseAccessAsk, parseBusinessList, parseBusinessRow, parseGoodwill, parseMe, parseOverview, parseSearch, parseSupportView, parseThread, parseTicketList, parseUnmasked } from "./types";

/**
 * C1's staff console routes (`/v1/admin/*`, docs/contracts/admin-console.md "C1: PHASE 1 IS BUILT"), called from the web's SERVER with the signed-in person's own token. Every call needs the second factor (the API says 403 second_factor_required if the
 * session has none) and a staff row (403 not_staff); the API re-checks both on every request, nothing here decides access. SERVER ONLY.
 */
const enc = encodeURIComponent;

export async function apiMe(token: string): Promise<StaffMe> {
  return parseMe(await apiRequest("/v1/admin/me", token));
}
export async function apiOverview(token: string): Promise<Overview> {
  return parseOverview(await apiRequest("/v1/admin/overview", token));
}
export async function apiSearch(token: string, q: string): Promise<SearchResults> {
  return parseSearch(await apiRequest(`/v1/admin/search?q=${enc(q)}`, token));
}
export async function apiAccess(token: string, tenantId: string, reasonCode: string, reasonText: string | null): Promise<AccessGrant> {
  const body = { tenant_id: tenantId, scope: "profile", reason_code: reasonCode, ...(reasonText ? { reason_text: reasonText } : {}) };
  return parseAccess(await apiRequest("/v1/admin/access", token, { method: "POST", body: JSON.stringify(body) }));
}
export async function apiBusinessView(token: string, tenantId: string, accessId: string): Promise<SupportView> {
  return parseSupportView(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}?access_id=${enc(accessId)}`, token));
}

/** Ask the business's Owner for a support visit (owner and support staff; 3 to 300 characters the Owner reads; one open request per business, asking again answers it). */
export async function apiAccessRequest(token: string, tenantId: string, reasonText: string): Promise<AccessAsk> {
  return parseAccessAsk(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/access-request`, token, { method: "POST", body: JSON.stringify({ reason_text: reasonText }) }));
}

const post = (token: string, path: string, body: unknown) => apiRequest(path, token, { method: "POST", body: JSON.stringify(body) });
const reasonBody = (code: string, text: string | null) => ({ reason_code: code, ...(text ? { reason_text: text } : {}) });

// Phase 2 (14 Nov): the support inbox and thread, the businesses list, pause / resume, goodwill credit and unmasking.
export async function apiTickets(token: string, status: TicketStatus | "active"): Promise<TicketList> {
  return parseTicketList(await apiRequest(`/v1/admin/support/tickets?status=${enc(status)}&limit=50`, token));
}
export async function apiThread(token: string, id: string): Promise<TicketThread> {
  return parseThread(await apiRequest(`/v1/admin/support/tickets/${enc(id)}`, token));
}
export async function apiReply(token: string, id: string, body: string, kind: "reply" | "note"): Promise<TicketThread> {
  return parseThread(await post(token, `/v1/admin/support/tickets/${enc(id)}/reply`, { body, kind }));
}
export async function apiTicketStatus(token: string, id: string, status: TicketStatus): Promise<TicketThread> {
  return parseThread(await post(token, `/v1/admin/support/tickets/${enc(id)}/status`, { status }));
}
export async function apiAssign(token: string, id: string, staffId: string | null): Promise<TicketThread> {
  return parseThread(await post(token, `/v1/admin/support/tickets/${enc(id)}/assign`, { staff_id: staffId }));
}
export async function apiBusinesses(token: string, q: string, cursor: string | null): Promise<BusinessList> {
  const query = new URLSearchParams({ sort: "last_activity", limit: "30" });
  if (q) query.set("q", q);
  if (cursor) query.set("cursor", cursor);
  return parseBusinessList(await apiRequest(`/v1/admin/businesses?${query.toString()}`, token));
}
export async function apiPause(token: string, tenantId: string, code: string, text: string | null): Promise<BusinessRow> {
  return parseBusinessRow(await post(token, `/v1/admin/businesses/${enc(tenantId)}/assistant/pause`, reasonBody(code, text)));
}
export async function apiResume(token: string, tenantId: string, code: string, text: string | null): Promise<BusinessRow> {
  return parseBusinessRow(await post(token, `/v1/admin/businesses/${enc(tenantId)}/assistant/resume`, reasonBody(code, text)));
}
// The "Talk to us" messages (owner and support staff; each read is written to the staff log)
export async function apiContacts(token: string): Promise<ContactRequest[]> {
  return parseContacts(await apiRequest("/v1/admin/contact-requests?limit=100", token));
}

// Who asked for early access (owner and support staff; each read is written to the staff log; never a phone or e-mail)
export async function apiEarlyAccess(token: string, cursor: string | null): Promise<EarlyAccessPage> {
  const p = new URLSearchParams({ limit: "50" });
  if (cursor) p.set("cursor", cursor);
  return parseEarlyAccess(await apiRequest(`/v1/admin/early-access-requests?${p.toString()}`, token));
}

// The invoice register and credit notes (30 Nov 2026; owner and finance)
export type InvoiceQuery = { from: string; to: string; kind: InvoiceKind | null; q: string; cursor: string | null };
export async function apiInvoices(token: string, query: InvoiceQuery): Promise<Register> {
  const p = new URLSearchParams({ from: query.from, to: query.to, limit: "50" });
  if (query.kind) p.set("kind", query.kind);
  if (query.q) p.set("q", query.q);
  if (query.cursor) p.set("cursor", query.cursor);
  return parseRegister(await apiRequest(`/v1/admin/money/invoices?${p.toString()}`, token));
}
export async function apiCreditNote(token: string, tenantId: string, number: string, input: { totalPaise: number; code: string; text: string; key: string }): Promise<CreditNoteDone> {
  return parseCreditNote(await post(token, `/v1/admin/businesses/${enc(tenantId)}/invoices/${enc(number)}/credit-note`, { total_paise: input.totalPaise, reason_code: input.code, reason_text: input.text, idempotency_key: input.key }));
}
export async function apiPaymentsCheck(token: string): Promise<PaymentsChecked> {
  return parsePaymentsChecked(await post(token, "/v1/admin/money/payments-check", {}));
}
export async function apiGoodwill(token: string, tenantId: string, input: { amountPaise: number; confirmPaise: number; code: string; text: string; key: string }): Promise<GoodwillResult> {
  return parseGoodwill(await post(token, `/v1/admin/businesses/${enc(tenantId)}/goodwill-credit`, { amount_paise: input.amountPaise, confirm_paise: input.confirmPaise, reason_code: input.code, reason_text: input.text, idempotency_key: input.key }));
}
export async function apiUnmask(token: string, tenantId: string, accessId: string, code: string, text: string): Promise<Unmasked> {
  return parseUnmasked(await post(token, `/v1/admin/businesses/${enc(tenantId)}/unmask`, { access_id: accessId, ...reasonBody(code, text) }));
}

/** Businesses whose Owner has this e-mail (or one starting with it; owner, support, finance; logged): `GET /v1/admin/businesses/by-email`. */
export async function apiByEmail(token: string, email: string): Promise<BusinessRow[]> {
  const o = await apiRequest(`/v1/admin/businesses/by-email?email=${enc(email.trim().slice(0, 120))}`, token);
  const list = o && typeof o === "object" && Array.isArray((o as { businesses?: unknown }).businesses) ? (o as { businesses: unknown[] }).businesses : [];
  return list.map(parseBusinessRow);
}
