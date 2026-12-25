import type { DeskFilter, DeskLead } from "@/lib/lead-desk/leads";
import { LEAD_STATUSES, type LeadStatus, type LeadStatusRead } from "@/lib/lead-desk/leads";
import { parseProfile, type FixField, type LeadProfile } from "@/lib/lead-desk/profile";

import { ApiContractError, apiRequest } from "./client";
import { fetchContact, isCanonicalUuid } from "./crm";
import { bad, list, oneOf, optIso, optStr, readRows, rec, str } from "./shape";

/**
 * The leads of Lead Desk from the CRM (night 4, part A6): `GET /v1/tenants/{id}/leads` (a page, newest first) and the name of each lead's contact; `PATCH /leads/{id}` hands a lead to a member (`owner_user_id`). The history of one
 * lead (`GET /leads/{id}/touches`, every time the same person arrived again) is read here too. SERVER ONLY, with the person's own token.
 */
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}`;
};
const NAME_FALLBACK = "";

/** A status word this screen knows, or `unknown` (logged): the lead is shown as "Needs a look", never dropped and never a broken page. */
function statusRead(v: unknown): LeadStatusRead {
  if (typeof v === "string" && (LEAD_STATUSES as readonly string[]).includes(v)) return v as LeadStatus;
  console.warn(`Leads: a lead with the unknown status "${String(v).slice(0, 40)}" is shown as "Needs a look"`);
  return "unknown";
}

export function parseLeadPage(json: unknown): { rows: { id: string; contactId: string | null; displayName: string | null; source: string | null; status: LeadStatusRead; ownerUserId: string | null; createdAt: string; profile: LeadProfile | null; isNew: boolean }[]; nextCursor: string | null; total: number | null } {
  const x = rec(json, "leads");
  return {
    rows: readRows(x.items, "leads", (row) => {
      const r = rec(row, "lead");
      const id = str(r.id, "id", 80);
      if (!isCanonicalUuid(id)) bad("id");
      const contact = r.contact_id === null || r.contact_id === undefined ? null : str(r.contact_id, "contact_id", 80);
      const owner = r.owner_user_id === null || r.owner_user_id === undefined ? null : str(r.owner_user_id, "owner_user_id", 80);
      return { id, contactId: contact, displayName: optStr(r.display_name, "display_name", 200), source: optStr(r.source, "source", 100), status: statusRead(r.status), ownerUserId: owner, createdAt: optIso(r.created_at, "created_at") ?? "", profile: parseProfile(r.profile), isNew: r.is_new === true };
    }, 200),
    nextCursor: optStr(x.next_cursor, "next_cursor", 300),
    // how many leads match the same filters (C1, 25 Dec 2026); absent = an API from before it: the page falls back to Next / First page
    total: typeof x.total === "number" && Number.isInteger(x.total) && x.total >= 0 && x.total <= 1_000_000 ? x.total : null,
  };
}

/** One page of leads with the contact's name (contacts that cannot be read show no name: the screen says "Lead"). */
export const DESK_PAGE = 25;
/** One page of leads: by `cursor` (the next page) or by `offset` (a numbered page; an API without it answers as from the start, and its `total` is then absent); never both (the API refuses that). */
export async function listDeskLeads(token: string, tenantId: string, cursor?: string | null, filter?: DeskFilter, offset?: number | null): Promise<{ leads: DeskLead[]; nextCursor: string | null; total: number | null }> {
  const q = new URLSearchParams({ limit: String(DESK_PAGE) });
  if (typeof offset === "number" && offset > 0) q.set("offset", String(Math.floor(offset)));
  else if (cursor) q.set("cursor", cursor);
  // the API narrows the list itself (so a page is never spent on leads the person filtered out); "mine" and "hot" are this app's own
  if (filter) {
    if (filter.status) q.set("status", filter.status);
    if (filter.source) q.set("source", filter.source);
    if (filter.urgency) q.set("urgency", filter.urgency);
    if (filter.q) q.set("q", filter.q);
    if (!filter.junk) q.set("junk", "hide"); // flagged, never deleted: out of the list until the person asks for it
  }
  const page = parseLeadPage(await apiRequest(`${base(tenantId)}/leads?${q}`, token));
  // the API names the lead itself (`display_name`: name, else phone, else "New enquiry"); an older API leaves it to the contact read, one per lead
  const names = await Promise.allSettled(page.rows.map((r) => (r.displayName === null && r.contactId && isCanonicalUuid(r.contactId) ? fetchContact(token, tenantId, r.contactId) : Promise.reject(new Error("none")))));
  return {
    leads: page.rows.map((r, i) => {
      const contact = names[i].status === "fulfilled" ? (names[i] as PromiseFulfilledResult<{ full_name: string; phone: string | null }>).value : null;
      const { displayName, ...lead } = r;
      return { ...lead, name: displayName ?? (contact ? contact.full_name : NAME_FALLBACK), phone: contact?.phone ?? null, hot: false };
    }),
    nextCursor: page.nextCursor,
    total: page.total,
  };
}

/** A page of leads for the Reports page: only when each arrived and where from (no contact reads), newest first; `junk=hide` as the Lead Desk does. */
export async function listLeadArrivals(token: string, tenantId: string, cursor?: string | null): Promise<{ rows: { createdAt: string; source: string | null }[]; nextCursor: string | null }> {
  const q = new URLSearchParams({ limit: "100", junk: "hide" });
  if (cursor) q.set("cursor", cursor);
  const page = parseLeadPage(await apiRequest(`${base(tenantId)}/leads?${q}`, token));
  return { rows: page.rows.map((r) => ({ createdAt: r.createdAt, source: r.source })), nextCursor: page.nextCursor };
}

export async function setLeadOwner(token: string, tenantId: string, leadId: string, ownerUserId: string | null): Promise<void> {
  if (!isCanonicalUuid(leadId)) throw new ApiContractError("id");
  await apiRequest(`${base(tenantId)}/leads/${leadId}`, token, { method: "PATCH", body: JSON.stringify({ owner_user_id: ownerUserId }) });
}

/** The person opened the lead: it is not "new" for them any more (`POST /leads/{id}/seen`, 204). Best effort: a failure changes nothing on screen. */
export async function markLeadSeen(token: string, tenantId: string, leadId: string): Promise<void> {
  if (!isCanonicalUuid(leadId)) throw new ApiContractError("id");
  await apiRequest(`${base(tenantId)}/leads/${leadId}/seen`, token, { method: "POST", body: JSON.stringify({}) });
}

export type Touch = { at: string; kind: "first" | "repeat"; source: string; message: string | null };
export function parseTouches(json: unknown): { items: Touch[]; flags: ("dnd" | "invalid_number")[] } {
  const x = rec(json, "touches");
  return {
    items: list(x.items, "items", 200).map((row) => {
      const r = rec(row, "touch");
      return { at: optIso(r.at, "at") ?? "", kind: oneOf(r.kind, ["first", "repeat"] as const, "kind"), source: str(r.source, "source", 40), message: optStr(r.message, "message", 1000) };
    }),
    flags: list(x.flags ?? [], "flags", 5).map((f) => oneOf(f, ["dnd", "invalid_number"] as const, "flag")),
  };
}
export async function getTouches(token: string, tenantId: string, leadId: string): Promise<ReturnType<typeof parseTouches>> {
  if (!isCanonicalUuid(leadId)) throw new ApiContractError("id");
  return parseTouches(await apiRequest(`${base(tenantId)}/leads/${leadId}/touches`, token));
}

/** The lead's normalised profile (`GET /leads/{id}`); null when the API gives none. */
export async function getLeadProfile(token: string, tenantId: string, leadId: string): Promise<LeadProfile | null> {
  if (!isCanonicalUuid(leadId)) throw new ApiContractError("id");
  const x = rec(await apiRequest(`${base(tenantId)}/leads/${leadId}`, token), "lead");
  return parseProfile(x.profile);
}

/** One tap fixes a field (`PATCH /leads/{id}/profile`): the value is kept for good and never overwritten by a later guess. `null` clears it. */
export async function fixLeadField(token: string, tenantId: string, leadId: string, field: FixField, value: string | null): Promise<void> {
  if (!isCanonicalUuid(leadId)) throw new ApiContractError("id");
  await apiRequest(`${base(tenantId)}/leads/${leadId}/profile`, token, { method: "PATCH", body: JSON.stringify({ [field]: value }) });
}
