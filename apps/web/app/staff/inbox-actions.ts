"use server";

import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";
import { ApiRequestError } from "@/lib/api/client";
import { type InboxAction, type InboxKind, apiInboxAction } from "@/lib/staff/inbox";
import { staffSource } from "@/lib/staff/load";
import { type Failure, attempt } from "@/lib/staff/source";

/**
 * The inbox's actions (C1's admin-console-inbox.md): reply by e-mail (from support@), note, close with note, reopen, make a ticket (contact messages, for a business staff picked). Notes-level: no fresh code; every one is an
 * audit row. Checked here again (the API checks a third time); a refusal is a closed word. The answer tells the page whether the reply was SENT (`delivered`), so "saved, not sent" can be said.
 */
export type InboxOutcome = { ok: true; ticketId: string | null } | { ok: false; failure: Failure | "no_email" };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const text = (v: unknown, min: number, max: number): string | null => (typeof v === "string" && v.trim().length >= min && v.trim().length <= max ? v.trim() : null);

export async function checkInbox(kind: unknown, id: unknown, a: unknown): Promise<{ kind: InboxKind; id: string; action: InboxAction } | null> {
  if ((kind !== "contact" && kind !== "early") || typeof id !== "string" || !UUID.test(id) || typeof a !== "object" || a === null) return null;
  const x = a as Record<string, unknown>;
  switch (x.action) {
    case "reply": {
      const subject = text(x.subject, 3, 140);
      const body = text(x.body, 1, 4000);
      return subject && body ? { kind, id, action: { action: "reply", subject, body } } : null;
    }
    case "note": {
      const body = text(x.body, 1, 1000);
      return body ? { kind, id, action: { action: "note", body } } : null;
    }
    case "close": {
      const note = text(x.note, 1, 1000);
      return note ? { kind, id, action: { action: "close", note } } : null;
    }
    case "reopen":
      return { kind, id, action: { action: "reopen" } };
    case "ticket":
      return kind === "contact" && typeof x.tenantId === "string" && UUID.test(x.tenantId) ? { kind, id, action: { action: "ticket", tenantId: x.tenantId } } : null;
    default:
      return null;
  }
}

export async function inboxAction(kind: string, id: string, action: unknown): Promise<InboxOutcome> {
  const { role } = await staffSource();
  const r = await checkInbox(kind, id, action);
  if (!r) return { ok: false, failure: "invalid" };
  if (staffConsole() !== "on") {
    // the sample: refuses as the API does, remembers nothing (a refresh shows the sample again)
    if (role !== "owner" && role !== "support") return { ok: false, failure: "no_access" };
    if (r.action.action === "reply" && r.kind === "contact" && r.id.endsWith("1")) return { ok: false, failure: "no_email" };
    return { ok: true, ticketId: r.action.action === "ticket" ? "t-sample" : null };
  }
  const user = await requireUser();
  const got = await attempt(async () => {
    try {
      return await apiInboxAction(user.accessToken, r.kind, r.id, r.action);
    } catch (e) {
      if (e instanceof ApiRequestError && e.status === 409 && e.code === "no_email") return "no_email" as const;
      throw e;
    }
  }, "inbox");
  if (!got.ok) return { ok: false, failure: got.failure };
  return got.data === "no_email" ? { ok: false, failure: "no_email" } : { ok: true, ticketId: got.data.ticketId };
}
