import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, iso, list, rec, str, word } from "@/lib/api/shape";

/**
 * Contact requests and Early access as working inboxes (planner's order from the owner's screenshot, 13 Dec 2026; C1's docs/contracts/admin-console-inbox.md, #1419): a list with status and a short
 * preview, one request with its full words, replies and notes, and the actions Reply by e-mail (from support@), Make a ticket, Close with note, Reopen, Note. The list reader also takes TODAY's answer (no id, no status:
 * every row "new" and not openable), so the page keeps working until C1's routes are on a server. SERVER-SAFE except the `api*` calls.
 */
export type InboxKind = "contact" | "early";
export const STATUSES: Record<InboxKind, readonly string[]> = { contact: ["new", "replied", "closed"], early: ["new", "reached", "set_up", "closed"] };
export type InboxRow = { id: string | null; ref: string; name: string; status: string; preview: string; topic: string | null; language: string | null; at: string; ticketId: string | null; hasEmail: boolean; hasPhone: boolean };
export type InboxList = { items: InboxRow[]; counts: Record<string, number> | null; nextCursor: string | null };
export type InboxEntry = { id: string; at: string; staff: string; body: string; subject?: string; delivered?: boolean; kind: "reply" | "note" };
export type InboxDetail = { row: InboxRow; message: string; facts: { label: string; value: string }[]; phone: string | null; email: string | null; history: InboxEntry[]; ticket: { id: string; subject: string; business: string } | null; handledBy: string | null };

const opt = (v: unknown, what: string, max = 400): string | null => (v === undefined || v === null || v === "" ? null : str(v, what, max));
const statusOf = (v: unknown, kind: InboxKind): string => {
  if (v === undefined || v === null) return "new";
  const s = word(v, "status", 20);
  return STATUSES[kind].includes(s) ? s : "new";
};
const cut = (s: string, n = 140): string => {
  const t = s.replace(/\s+/g, " ").trim();
  if (t.length <= n) return t;
  const at = t.lastIndexOf(" ", n);
  return `${t.slice(0, at > 60 ? at : n)}…`;
};

function rowOf(x: Record<string, unknown>, kind: InboxKind): InboxRow {
  const id = typeof x.id === "string" && /^[0-9a-f-]{36}$/i.test(x.id) ? x.id : null;
  const words = opt(x.preview, "preview", 400) ?? opt(x.message, "message", 4000) ?? opt(x.sells, "sells", 400) ?? "";
  return {
    id,
    ref: kind === "contact" ? (opt(x.reference, "reference", 40) ?? id ?? "") : (id ?? ""),
    name: str(x.name, "name", 200),
    status: statusOf(x.status, kind),
    preview: cut(words),
    topic: opt(x.topic, "topic", 60) ?? opt(x.business_kind, "business_kind", 120) ?? opt(x.business_type, "business_type", 60),
    language: opt(x.language, "language", 8),
    at: iso(x.created_at, "created_at"),
    ticketId: opt(x.ticket_id, "ticket_id", 60),
    hasEmail: (x.has_email === true) || (typeof x.email === "string" && x.email !== ""),
    hasPhone: (x.has_phone === true) || (typeof x.phone === "string" && x.phone !== ""),
  };
}

export function parseInboxList(raw: unknown, kind: InboxKind): InboxList {
  const o = rec(raw, "inbox");
  const c = o.counts === undefined || o.counts === null ? null : rec(o.counts, "counts");
  return {
    items: list(o.items, "items", 200).map((r) => rowOf(rec(r, "row"), kind)),
    counts: c ? Object.fromEntries(STATUSES[kind].map((s) => [s, typeof c[s] === "number" ? (c[s] as number) : 0])) : null,
    nextCursor: cursorOf(o.next_cursor),
  };
}

/** The lists page with `next_cursor = {before_at, before_id}` (C1, 13 Dec): kept as one query string to pass back (`before_at=…&before_id=…`); a plain string is passed as `cursor`. */
function cursorOf(v: unknown): string | null {
  if (v === undefined || v === null) return null;
  if (typeof v === "string") return v.length <= 400 ? new URLSearchParams({ cursor: v }).toString() : null;
  const c = rec(v, "next_cursor");
  return new URLSearchParams({ before_at: iso(c.before_at, "next_cursor.before_at"), before_id: str(c.before_id, "next_cursor.before_id", 60) }).toString();
}
/** A page marker from the address back into the query the API takes (only the three known names, bounded). */
export function markerOf(q: Record<string, string | string[] | undefined>): string | null {
  const at = typeof q.before_at === "string" && q.before_at.length <= 40 ? q.before_at : null;
  const id = typeof q.before_id === "string" && /^[0-9a-f-]{1,60}$/i.test(q.before_id) ? q.before_id : null;
  if (at && id) return new URLSearchParams({ before_at: at, before_id: id }).toString();
  return null;
}

const entries = (v: unknown, kind: "reply" | "note"): InboxEntry[] =>
  (v === undefined || v === null ? [] : list(v, `${kind}s`, 200)).map((e) => {
    const x = rec(e, kind);
    const staff = x.staff === undefined || x.staff === null ? "" : str(rec(x.staff, "staff").name, "staff.name", 200);
    return {
      id: str(x.id, `${kind}.id`, 60),
      at: iso(x.at, `${kind}.at`),
      staff,
      body: str(x.body, `${kind}.body`, 4000),
      kind,
      ...(kind === "reply" ? { subject: opt(x.subject, "reply.subject", 200) ?? "", delivered: x.delivered === undefined ? true : bool(x.delivered, "reply.delivered") } : {}),
    };
  });

export function parseInboxDetail(raw: unknown, kind: InboxKind): InboxDetail {
  const o = rec(raw, "inbox detail");
  const r = rec(o.request, "request");
  const row = rowOf(r, kind);
  const facts: { label: string; value: string }[] = [];
  const add = (label: string, v: unknown, max = 200) => {
    const s = opt(v, label, max);
    if (s) facts.push({ label, value: s });
  };
  if (kind === "contact") {
    add("Reference", r.reference, 40);
    add("Kind of business", r.business_kind);
    add("Topic", r.topic, 60);
    add("Good time to call", r.good_time);
    add("Sent from", r.page);
    if (typeof r.call_ok === "boolean") facts.push({ label: "May we call", value: r.call_ok ? "Yes, they ticked it" : "No" });
  } else {
    add("Kind of business", r.business_type, 60);
    add("City or town", r.city);
    if (typeof r.ad_tick === "boolean") facts.push({ label: "Ad box", value: r.ad_tick ? "Ticked" : "Not ticked" });
    if (typeof r.marketing_ok === "boolean") facts.push({ label: "News and offers", value: r.marketing_ok ? "Yes" : "No" });
  }
  const history = [...entries(o.replies, "reply"), ...entries(o.notes, "note")].sort((a, b) => a.at.localeCompare(b.at));
  const t = o.ticket === undefined || o.ticket === null ? null : rec(o.ticket, "ticket");
  const hb = r.handled_by === undefined || r.handled_by === null ? null : rec(r.handled_by, "handled_by");
  return {
    row,
    message: opt(r.message, "message", 4000) ?? opt(r.sells, "sells", 400) ?? "",
    facts,
    phone: opt(r.phone, "phone", 60),
    email: opt(r.email, "email", 320),
    history,
    ticket: t ? { id: str(t.id, "ticket.id", 60), subject: opt(t.subject, "ticket.subject", 300) ?? "", business: opt(t.business_name, "ticket.business_name", 200) ?? "" } : null,
    handledBy: hb ? opt(hb.name, "handled_by.name", 200) : null,
  };
}

// ---- the API ----
const base = (kind: InboxKind) => (kind === "contact" ? "/v1/admin/contact-requests" : "/v1/admin/early-access-requests");
/** The early-access list with status and counts is its own route (the old list stays as it was). */
const listPath = (kind: InboxKind) => (kind === "contact" ? "/v1/admin/contact-requests" : "/v1/admin/early-access-inbox");
const enc = encodeURIComponent;
export async function apiInboxList(token: string, kind: InboxKind, status: string, cursor: string | null): Promise<InboxList> {
  const q = new URLSearchParams({ limit: "100", status });
  return parseInboxList(await apiRequest(`${listPath(kind)}?${q.toString()}${cursor ? `&${cursor}` : ""}`, token), kind);
}
export async function apiInboxDetail(token: string, kind: InboxKind, id: string): Promise<InboxDetail> {
  return parseInboxDetail(await apiRequest(`${base(kind)}/${enc(id)}`, token), kind);
}

export type InboxAction =
  | { action: "reply"; subject: string; body: string }
  | { action: "note"; body: string }
  | { action: "close"; note: string }
  | { action: "reopen" }
  | { action: "ticket"; tenantId: string };
/** One door for the actions; the answer is not read (the page reads the request again), except a new ticket's id. */
export async function apiInboxAction(token: string, kind: InboxKind, id: string, a: InboxAction): Promise<{ ticketId: string | null }> {
  const post = (path: string, body: unknown) => apiRequest(`${base(kind)}/${enc(id)}/${path}`, token, { method: "POST", body: JSON.stringify(body) });
  switch (a.action) {
    case "reply":
      await post("reply", { subject: a.subject, body: a.body });
      return { ticketId: null };
    case "note":
      await post("notes", { body: a.body });
      return { ticketId: null };
    case "close":
      // a contact request has its own close (with the note); early access: the note, then its status route
      if (kind === "contact") await post("close", { note: a.note });
      else {
        await post("notes", { body: a.note });
        await post("status", { status: "closed" });
      }
      return { ticketId: null };
    case "reopen":
      await (kind === "contact" ? post("reopen", {}) : post("status", { status: "new" }));
      return { ticketId: null };
    case "ticket": {
      if (kind !== "contact") throw new ApiRequestError(404, "not_found", "Not found.");
      const got = rec(await post("ticket", { tenant_id: a.tenantId }), "ticket answer");
      return { ticketId: opt(got.ticket_id, "ticket_id", 60) };
    }
  }
}

// ---- the made-up sample (mock) ----
const SAMPLE_WORDS = [
  "Hello, we sell cement and bricks in Anantapur. Many calls come after 7 pm and we miss them. Can your assistant answer in Telugu and tell customers the price per bag? Please call me tomorrow morning.",
  "I run a tuition centre. Parents ask about fees and timings on WhatsApp all day. Do you also handle WhatsApp, or only calls?",
  "Price question: is the number rent extra on top of ₹5 a minute?",
];
export function sampleInboxJson(kind: InboxKind, status: string, now: Date) {
  const ago = (h: number) => new Date(now.getTime() - h * 3_600_000).toISOString();
  const all =
    kind === "contact"
      ? [
          { id: "c0c0c0c0-0000-4000-8000-000000000001", reference: "TQ-SAMPLE01", name: "Sample Visitor A", status: "new", message: SAMPLE_WORDS[0], topic: "demo", language: "te", phone: "00000 00000", email: null, created_at: ago(2) },
          { id: "c0c0c0c0-0000-4000-8000-000000000002", reference: "TQ-SAMPLE02", name: "Sample Visitor B", status: "replied", message: SAMPLE_WORDS[1], topic: "question", language: "en", phone: null, email: "visitor@example.test", created_at: ago(20) },
          { id: "c0c0c0c0-0000-4000-8000-000000000003", reference: "TQ-SAMPLE03", name: "Sample Visitor C", status: "closed", message: SAMPLE_WORDS[2], topic: "pricing", language: "hi", phone: null, email: "c@example.test", created_at: ago(70) },
        ]
      : [
          { id: "e0e0e0e0-0000-4000-8000-000000000001", name: "Sample Bricks", status: "new", business_type: "other", city: "Anantapur", language: "te", created_at: ago(3), has_email: true, has_phone: true },
          { id: "e0e0e0e0-0000-4000-8000-000000000002", name: "Sample Tuition", status: "reached", business_type: "other", city: "Bengaluru", language: "kn", created_at: ago(30), has_email: false, has_phone: true },
        ];
  const items = all.filter((r) => status === "all" || r.status === status).map((r) => ({ ...r, preview: "message" in r ? cut(String(r.message)) : null, message: undefined }));
  const counts = Object.fromEntries(STATUSES[kind].map((s) => [s, all.filter((r) => r.status === s).length]));
  return { items, counts, next_cursor: null };
}
export function sampleDetailJson(kind: InboxKind, id: string, now: Date) {
  const row = sampleInboxJson(kind, "all", now).items.find((r) => r.id === id);
  if (!row) return null;
  const full = kind === "contact" ? SAMPLE_WORDS[Number(id.slice(-1)) - 1] : null;
  const at = (h: number) => new Date(now.getTime() - h * 3_600_000).toISOString();
  return {
    request: { ...row, message: full, good_time: kind === "contact" ? "Morning" : undefined, call_ok: kind === "contact" ? true : undefined, page: kind === "contact" ? "/talk-to-us" : undefined, phone: "00000 00000", email: kind === "contact" && id.endsWith("1") ? null : "visitor@example.test", ad_tick: kind === "early" ? false : undefined, marketing_ok: kind === "early" ? false : undefined },
    replies: row.status === "replied" || row.status === "reached" ? [{ id: "r1", at: at(10), staff: { id: "s1", name: "Anu S." }, subject: "Your question to Stack19", body: "Hello, thank you for writing. Yes, the assistant also answers on WhatsApp. Can we call you tomorrow at 11?", delivered: true }] : [],
    notes: [{ id: "n1", at: at(1), staff: { id: "s2", name: "Gowtham" }, body: "Call after 11 am, owner prefers Telugu." }],
  };
}
