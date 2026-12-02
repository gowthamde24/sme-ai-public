"use server";

import { redirect } from "next/navigation";

import { addCallPerson, callRefusalOf, getCallList, putOutgoingGoal, releaseCallPerson, setCallAgreement, startCalls } from "@/lib/api/call-list";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { parseEmployee } from "@/lib/api/employees";
import { requireUser } from "@/lib/auth/session";
import { AGREEMENT_WORDS_MAX, GOAL_MAX, GOAL_MIN, HOW_AGREED, PERSON_NAME_MAX, SAMPLE_CALL_LIST, agreementProblem, todayInIndia, type Agreement, type CallDone, type CallList, type CallRefusal, type HowAgreed } from "@/lib/employees/outgoing";
import { oneLine } from "@/lib/site/lead";
import { employeeScreens, outgoingCallScreens } from "@/lib/screens/flag";

/**
 * "Calls to people" (C1's docs/contracts/outgoing-employee.md; OUTGOING_CALL_SCREENS with EMPLOYEES). Owner and Admin read and change the list; only the Owner starts calls (the API asks for the second factor, and refuses while calling is
 * not switched on). Every input is checked again here; the API alone says who may be called. `mock` reads made-up people and changes nothing.
 */
const no = (error: CallRefusal): { ok: false; error: CallRefusal } => ({ ok: false, error });
async function who(tenantId: string, employeeId: string): Promise<{ token: string; role: string } | null> {
  if (employeeScreens() === "off" || outgoingCallScreens() === "off" || !isCanonicalUuid(tenantId) || !isCanonicalUuid(employeeId)) return null;
  const user = await requireUser();
  try {
    const { role } = await fetchTenant(user.accessToken, tenantId);
    return role === "owner" || role === "admin" ? { token: user.accessToken, role } : null;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return null;
  }
}
const wrap = async <T>(run: () => Promise<T>): Promise<CallDone<T>> => {
  try {
    return { ok: true, data: await run() };
  } catch (error) {
    return callRefusalOf(error);
  }
};
/** A write (never in `mock`), then the list as it is now. */
async function write(tenantId: string, employeeId: string, move: (token: string) => Promise<unknown>, ownerOnly = false): Promise<CallDone<CallList>> {
  const me = await who(tenantId, employeeId);
  if (!me || outgoingCallScreens() !== "on" || (ownerOnly && me.role !== "owner")) return no("forbidden");
  return wrap(async () => {
    await move(me.token);
    return getCallList(me.token, tenantId, employeeId);
  });
}

/** What the browser sent as an agreement: nothing recorded, or how AND a day that is not in the future. Anything else is refused. */
function readAgreement(v: unknown): Agreement | null {
  if (typeof v !== "object" || v === null) return null;
  const x = v as Record<string, unknown>;
  const how = x.how === null ? null : (HOW_AGREED as readonly unknown[]).includes(x.how) ? (x.how as HowAgreed) : undefined;
  const agreedOn = x.agreedOn === null ? null : typeof x.agreedOn === "string" ? x.agreedOn : undefined;
  if (how === undefined || agreedOn === undefined) return null;
  const words = how === null ? null : oneLine(x.words, AGREEMENT_WORDS_MAX);
  const out: Agreement = { how, agreedOn, words };
  return agreementProblem(out, todayInIndia()) === null ? out : null;
}

export async function loadCallListAction(tenantId: string, employeeId: string): Promise<CallDone<CallList>> {
  const me = await who(tenantId, employeeId);
  if (!me) return no("forbidden");
  if (outgoingCallScreens() === "mock") return { ok: true, data: SAMPLE_CALL_LIST };
  return wrap(() => getCallList(me.token, tenantId, employeeId));
}

export async function saveOutgoingGoalAction(tenantId: string, employeeId: string, goal: unknown): Promise<CallDone<{ goal: string | null }>> {
  const me = await who(tenantId, employeeId);
  if (!me || outgoingCallScreens() !== "on") return no("forbidden");
  const text = goal === null ? null : typeof goal === "string" ? goal.trim() : undefined;
  if (text === undefined) return no("validation_error");
  if (text !== null && text.length < GOAL_MIN) return no("too_short");
  if (text !== null && text.length > GOAL_MAX) return no("too_long");
  return wrap(async () => {
    const saved = parseEmployee(await putOutgoingGoal(me.token, tenantId, employeeId, text)).outgoing;
    return { goal: saved ? saved.goal : text };
  });
}

export async function addCallPersonAction(tenantId: string, employeeId: string, input: unknown): Promise<CallDone<CallList>> {
  const x = typeof input === "object" && input !== null ? (input as Record<string, unknown>) : {};
  const name = oneLine(x.name, PERSON_NAME_MAX);
  const phone = typeof x.phone === "string" && /^\+?\d{6,20}$/.test(x.phone) ? x.phone : null;
  const agreement = readAgreement(x.agreement);
  if (!name || !agreement) return no("validation_error");
  if (!phone) return no("not_indian_number");
  return write(tenantId, employeeId, (token) => addCallPerson(token, tenantId, employeeId, { name, phone, agreement }));
}

export async function setCallAgreementAction(tenantId: string, employeeId: string, personId: unknown, input: unknown): Promise<CallDone<CallList>> {
  const agreement = readAgreement(input);
  if (!agreement || typeof personId !== "string" || !isCanonicalUuid(personId)) return no("validation_error");
  return write(tenantId, employeeId, (token) => setCallAgreement(token, tenantId, employeeId, personId, agreement));
}

export async function releaseCallPersonAction(tenantId: string, employeeId: string, personId: unknown): Promise<CallDone<CallList>> {
  if (typeof personId !== "string" || !isCanonicalUuid(personId)) return no("validation_error");
  return write(tenantId, employeeId, (token) => releaseCallPerson(token, tenantId, employeeId, personId));
}

export async function startCallsAction(tenantId: string, employeeId: string): Promise<CallDone<CallList>> {
  return write(tenantId, employeeId, (token) => startCalls(token, tenantId, employeeId), true);
}
