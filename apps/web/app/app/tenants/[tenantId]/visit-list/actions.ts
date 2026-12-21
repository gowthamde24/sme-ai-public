"use server";

import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { addVisitList, planVisitList, visitErrorOf } from "@/lib/api/visit-lists";
import { requireUser } from "@/lib/auth/session";
import { clock } from "@/lib/clock";
import { TASK_LANGS, type TaskLang } from "@/lib/tasks/types";
import { todayInIndia } from "@/components/v2/app/visits/dates";
import { ASKED_MAX, NAME_MAX, isEmptyRow, problemsOf, readDate, type VisitAdded, type VisitError, type VisitPerson } from "@/lib/visit-list/types";

/**
 * The visit list, the two moves (owner's line RC-VISIT1): send the people with the ticked statement, then make the call plan. Owner, Admin and Sales, as the API allows; the approval of the plan is the ordinary one (the Owner, with the
 * second factor), so nothing here calls anybody. Every input is checked again on the server; nothing of a person is logged; the API's words never reach the screen.
 */
export type VisitDone<T> = { ok: true; data: T } | { ok: false; error: VisitError };
export type VisitSend = { listId: string; confirmed: boolean; statementVersion: string; statementLanguage: string; people: VisitPerson[] };
const WRITERS = new Set(["owner", "admin", "sales"]);
const DAYS_MOST = 60;

async function writer(tenantId: string): Promise<string | VisitError> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId)) return "not_available";
  try {
    return WRITERS.has((await fetchTenant(user.accessToken, tenantId)).role) ? `t:${user.accessToken}` : "forbidden";
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return "down";
  }
}
const isPerson = (p: unknown): p is VisitPerson => typeof p === "object" && p !== null && (["name", "phone", "visitedOn", "askedAbout"] as const).every((k) => typeof (p as Record<string, unknown>)[k] === "string");

export async function addVisitListAction(tenantId: string, input: VisitSend): Promise<VisitDone<VisitAdded>> {
  if (input?.confirmed !== true) return { ok: false, error: "consent" };
  const { listId, statementVersion, statementLanguage, people } = input;
  if (typeof listId !== "string" || !isCanonicalUuid(listId) || typeof statementVersion !== "string" || typeof statementLanguage !== "string" || !Array.isArray(people) || people.length === 0 || people.length > 1000 || !people.every(isPerson)) return { ok: false, error: "invalid" };
  const today = todayInIndia(clock());
  // the API is the judge of the days; the web only refuses what can never be right (a row that is empty or half filled)
  if (people.some((p) => isEmptyRow(p) || p.name.length > NAME_MAX || p.askedAbout.length > ASKED_MAX || problemsOf(p, today, DAYS_MOST).length > 0)) return { ok: false, error: "invalid" };
  const got = await writer(tenantId);
  if (!got.startsWith("t:")) return { ok: false, error: got as VisitError };
  try {
    const clean = people.map((p) => ({ name: p.name.trim(), phone: p.phone.trim(), visitedOn: readDate(p.visitedOn, today) as string, askedAbout: p.askedAbout.trim() }));
    return { ok: true, data: await addVisitList(got.slice(2), tenantId, { listId, statementVersion, statementLanguage, people: clean }) };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: visitErrorOf(error) };
  }
}

export async function planVisitListAction(tenantId: string, language: string, listId: string): Promise<VisitDone<{ taskId: string }>> {
  if (typeof listId !== "string" || !isCanonicalUuid(listId)) return { ok: false, error: "invalid" };
  const got = await writer(tenantId);
  if (!got.startsWith("t:")) return { ok: false, error: got as VisitError };
  try {
    const lang: TaskLang = (TASK_LANGS as readonly string[]).includes(language) ? (language as TaskLang) : "en";
    return { ok: true, data: { taskId: await planVisitList(got.slice(2), tenantId, listId, lang) } };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: visitErrorOf(error) };
  }
}
