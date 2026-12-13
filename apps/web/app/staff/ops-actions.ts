"use server";

import { redirect } from "next/navigation";

import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";
import { CHANNELS, PRIORITIES, apiAckAlert, apiAddNote, apiNewTicket } from "@/lib/staff/ops";
import { staffSource } from "@/lib/staff/load";
import { attempt } from "@/lib/staff/source";

/**
 * The existing-API screens' actions as plain FORM actions (no script in the page): acknowledge an alert, add a note to a business, make a ticket by hand. Each checks its input again (the API checks a third time), then goes back
 * to the page with `?done=` or `?failed=` for the page to say so in words. Only addresses of this console are ever used to go back.
 */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const field = (f: FormData, k: string) => (typeof f.get(k) === "string" ? String(f.get(k)).trim() : "");
const back = (path: string, q: Record<string, string>) => {
  const safe = /^\/staff(\/[A-Za-z0-9/_-]*)?$/.test(path) ? path : "/staff";
  return `${safe}?${new URLSearchParams(q).toString()}`;
};

async function run(work: (token: string) => Promise<unknown>): Promise<boolean> {
  await staffSource(); // 404 when the console is off; signed out goes to sign in
  if (staffConsole() !== "on") return true; // the sample remembers nothing
  const t = (await requireUser()).accessToken;
  return (await attempt(() => work(t), "ops")).ok;
}

export async function ackAlertAction(id: string, keep: string): Promise<void> {
  if (!UUID.test(id)) redirect(back("/staff/alerts", { failed: "invalid" }));
  const ok = await run((t) => apiAckAlert(t, id));
  redirect(back("/staff/alerts", { ...(keep ? { role: keep } : {}), ...(ok ? { done: "ack" } : { failed: "ack" }) }));
}

export async function addNoteAction(tenantId: string, access: string, form: FormData): Promise<void> {
  const body = field(form, "body");
  const to = `/staff/businesses/${UUID.test(tenantId) ? tenantId : ""}`;
  if (!UUID.test(tenantId) || body.length < 1 || body.length > 1000) redirect(back(to, { access, failed: "note" }));
  const ok = await run((t) => apiAddNote(t, tenantId, body));
  redirect(`${back(to, { access, ...(ok ? { done: "note" } : { failed: "note" }) })}#notes`);
}

/** `tenantId` is bound from the page's address (/staff/support/new/<business>), never read from the form. */
export async function newTicketAction(tenantId: string, form: FormData): Promise<void> {
  const subject = field(form, "subject");
  const channel = field(form, "channel");
  const priority = field(form, "priority");
  if (!UUID.test(tenantId) || subject.length < 3 || subject.length > 140 || !CHANNELS.includes(channel as never) || !PRIORITIES.includes(priority as never)) redirect(back(`/staff/support/new/${UUID.test(tenantId) ? tenantId : ""}`, { failed: "invalid" }));
  let id = "";
  const ok = await run(async (t) => {
    id = await apiNewTicket(t, { tenantId, subject, channel: channel as (typeof CHANNELS)[number], priority: priority as (typeof PRIORITIES)[number] });
  });
  if (!ok) redirect(back(`/staff/support/new/${tenantId}`, { failed: "ticket" }));
  redirect(id && /^[0-9a-f-]{36}$/i.test(id) ? `/staff/support/${id}` : back("/staff/support", { done: "ticket" }));
}
