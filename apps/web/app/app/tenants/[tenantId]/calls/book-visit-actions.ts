"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import type { BookFromCallInput, BookFromCallResult } from "@/components/v2/app/calls/book-from-call-types";
import { dayShort, isDay } from "@/components/v2/app/visits/dates";
import { indiaClock } from "@/components/v2/app/today/time";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { bookVisitFromCall } from "@/lib/api/call-book-visit";
import { getCallBrief } from "@/lib/api/calls";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { mayBookFromCall } from "@/lib/calls/visit-asked";

import { refusalOf } from "../visits/visits-refusals";

const SLOT = /^([01]\d|2[0-3]):[0-5]\d$/;
/** The new refusals of "Book this visit" (C1's FINAL contract), each with a sentence of its own; `stale` where the call has changed under the screen. */
const CALL_CODES: Readonly<Record<string, { key: string; stale?: boolean }>> = {
  test_call: { key: "calls6.bv.r.test_call" },
  no_number: { key: "calls6.bv.r.no_number" },
  do_not_call: { key: "calls6.bv.r.do_not_call" },
  already_booked: { key: "calls6.bv.r.already_booked", stale: true },
  visit_cancelled: { key: "calls6.bv.r.visit_cancelled", stale: true },
  call_state: { key: "calls6.bv.r.call_state", stale: true },
};
/** A name the API makes for a caller without one ("Caller ending 123"): never told to the person as a customer's name. */
const placeholder = (name: string): boolean => /^caller ending\b/i.test(name.trim());
const same = (a: string, b: string): boolean => a.trim().replace(/\s+/g, " ").toLowerCase() === b.trim().replace(/\s+/g, " ").toLowerCase();

/**
 * "Book this visit" on an incoming call that asked for one (Owner, Admin, Sales): ONE press books the visit and saves the caller as a customer (C1's POST /calls/{id}/book-visit). The caller gets a WhatsApp confirmation only when the box beside the button was shown and ticked.
 * The call is read first only to know whether it already had a customer (a number that is already a customer keeps its saved name: then "Already a customer: <name>"); that read failing changes nothing.
 * Today, the call pages and Visits are read again after a booking. A 404 is an API without the route (or an unknown call): "Booking from a call is not available yet".
 */
export async function bookVisitFromCallAction(tenantId: string, input: BookFromCallInput): Promise<BookFromCallResult> {
  const lang = await getLang();
  const t = appT(lang);
  const say = (key: string, vars?: Record<string, string>) => t(key as "today.err.generic", vars);
  const name = typeof input?.name === "string" ? input.name.trim().replace(/\s+/g, " ") : "";
  if (!isCanonicalUuid(tenantId) || !input || !isCanonicalUuid(input.callId) || !isDay(input.date) || typeof input.slot !== "string" || !SLOT.test(input.slot) || name.length > 120 || (input.sendConfirmation !== undefined && typeof input.sendConfirmation !== "boolean")) return { ok: false, error: say("visits.err.invalid") };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (!mayBookFromCall(role)) return { ok: false, error: say("today.err.role") };
    const before = await getCallBrief(user.accessToken, tenantId, input.callId).catch((e: unknown) => {
      if (e instanceof ApiAuthError) throw e;
      return null;
    });
    const out = await bookVisitFromCall(user.accessToken, tenantId, input.callId, { date: input.date, slot: input.slot, name: name || null, ...(input.sendConfirmation === undefined ? {} : { sendConfirmation: input.sendConfirmation }) });
    for (const path of [`/app/tenants/${tenantId}/calls`, `/app/tenants/${tenantId}`, `/app/tenants/${tenantId}/visits`]) revalidatePath(path);
    const when = `${dayShort(out.visit.date, lang)}, ${indiaClock(out.visit.starts_at)}`;
    const saved = out.visit.contact_name?.trim() ?? "";
    // the number was already a customer's: the API says so (contact_existed true; false = a new customer, nothing to say); without its answer (null, or an older API) the web infers it: the call had a customer before the press, or the saved name is not the one typed (a typed name never overwrites it)
    const known = out.contactExisted === true || out.contactExisted === false ? out.contactExisted : before?.leadId != null || (name !== "" && saved !== "" && !same(saved, name));
    const existing = known && saved !== "" && !placeholder(saved) ? say("calls6.bv.existing", { name: saved }) : null;
    return { ok: true, message: [say(out.replayed ? "calls6.bv.replayed" : "calls6.bv.done", { when }), ...(input.sendConfirmation === true && !out.replayed ? [say("visits.wa.going")] : [])].join(". "), existing };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      const own = CALL_CODES[error.code];
      if (own) return { ok: false, error: say(own.key), ...(own.stale ? { stale: true } : {}) };
      if (error.status === 404 || error.status === 405) return { ok: false, error: say("calls6.bv.r.unavailable") };
    }
    const r = refusalOf(error);
    return { ok: false, error: say(r.key), ...(r.stale ? { stale: true } : {}) };
  }
}
