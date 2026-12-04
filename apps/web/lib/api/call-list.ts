import { BLOCKED_WHY, CALL_OWN_REFUSALS, CALL_REPLIES, CALL_STATES, HOW_AGREED, type Agreement, type BlockedWhy, type CallDone, type CallList, type CallPerson, type CallRefusal, type CallResult } from "@/lib/employees/outgoing";

import { ApiAuthError, ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bool, oneOf, optStr, readRows, rec, str } from "./shape";

/**
 * An employee's call list and its outgoing goal (C1's docs/contracts/outgoing-employee.md). SERVER ONLY, with the person's own token.
 *   PUT /employees/{id} {outgoing:{goal}}   GET /employees/{id}/call-list   POST .../people   PUT .../people/{pid}   POST .../people/{pid}/release (our API has no DELETE routes; planner, 1 Dec)   POST .../start
 */
const employeePath = (tenantId: string, employeeId: string): string => {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(employeeId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/employees/${employeeId}`;
};
const listPath = (tenantId: string, employeeId: string): string => `${employeePath(tenantId, employeeId)}/call-list`;
const personPath = (tenantId: string, employeeId: string, personId: string): string => {
  if (!isCanonicalUuid(personId)) throw new ApiContractError("person id");
  return `${listPath(tenantId, employeeId)}/people/${personId}`;
};

function parseAgreement(v: unknown): Agreement | null {
  if (v === null || v === undefined) return null;
  const x = rec(v, "agreement");
  return { how: x.how === null || x.how === undefined ? null : oneOf(x.how, HOW_AGREED, "how"), agreedOn: optStr(x.agreed_on, "agreed_on", 10), words: optStr(x.words, "words", 1000) };
}
function parseResult(v: unknown): CallResult | null {
  if (v === null || v === undefined) return null;
  const x = rec(v, "result");
  return { state: oneOf(x.state, CALL_STATES, "state"), reply: x.reply === null || x.reply === undefined ? null : oneOf(x.reply, CALL_REPLIES, "reply"), note: optStr(x.note, "note", 1000), at: optStr(x.at, "at", 40) };
}
export function parseCallPerson(row: unknown): CallPerson {
  const x = rec(row, "person");
  const blocked: BlockedWhy | null = x.blocked === null || x.blocked === undefined ? null : (BLOCKED_WHY as readonly unknown[]).includes(x.blocked) ? (x.blocked as BlockedWhy) : "other";
  return {
    id: str(x.id, "id", 64),
    contactId: optStr(x.contact_id, "contact_id", 64),
    name: str(x.name, "name", 200),
    phoneHint: optStr(x.phone_hint, "phone_hint", 40),
    agreement: parseAgreement(x.agreement),
    ready: bool(x.ready, "ready") && blocked === null, // a person with a reason against them is never drawn as ready
    blocked,
    result: parseResult(x.result),
  };
}
export function parseCallList(json: unknown): CallList {
  const x = rec(json, "call list");
  const calling = rec(x.calling, "calling");
  const hours = rec(x.hours, "hours");
  return { people: readRows(x.people, "people", parseCallPerson, 500), callingOn: calling.on === true, hours: { from: str(hours.from, "from", 5), to: str(hours.to, "to", 5) } };
}

const wireAgreement = (a: Agreement) => ({ how: a.how, agreed_on: a.agreedOn, words: a.words });

export const getCallList = async (token: string, tenantId: string, employeeId: string): Promise<CallList> => parseCallList(await apiRequest(listPath(tenantId, employeeId), token));
export async function addCallPerson(token: string, tenantId: string, employeeId: string, input: { name: string; phone: string; agreement: Agreement }): Promise<CallPerson> {
  return parseCallPerson(await apiRequest(`${listPath(tenantId, employeeId)}/people`, token, { method: "POST", body: JSON.stringify({ name: input.name, phone: input.phone, agreement: wireAgreement(input.agreement) }) }));
}
export async function setCallAgreement(token: string, tenantId: string, employeeId: string, personId: string, agreement: Agreement): Promise<void> {
  await apiRequest(personPath(tenantId, employeeId, personId), token, { method: "PUT", body: JSON.stringify({ agreement: wireAgreement(agreement) }) });
}
export async function releaseCallPerson(token: string, tenantId: string, employeeId: string, personId: string): Promise<void> {
  await apiRequest(`${personPath(tenantId, employeeId, personId)}/release`, token, { method: "POST" });
}
export async function startCalls(token: string, tenantId: string, employeeId: string): Promise<void> {
  await apiRequest(`${listPath(tenantId, employeeId)}/start`, token, { method: "POST" });
}
export async function putOutgoingGoal(token: string, tenantId: string, employeeId: string, goal: string | null): Promise<unknown> {
  return apiRequest(employeePath(tenantId, employeeId), token, { method: "PUT", body: JSON.stringify({ outgoing: { goal } }) });
}

/** A refusal as one of the screen's closed words; a lost session goes on to sign-in. `outgoing_goal_invalid` says which in `reason`. */
export function callRefusalOf(error: unknown): Extract<CallDone<never>, { ok: false }> {
  if (error instanceof ApiAuthError) throw error;
  const no = (word: CallRefusal) => ({ ok: false as const, error: word });
  if (!(error instanceof ApiRequestError)) return no("unavailable");
  for (const word of [error.reason, error.code]) if (word !== undefined && (CALL_OWN_REFUSALS as readonly string[]).includes(word)) return no(word as CallRefusal);
  if (error.status === 429) return no("rate_limited");
  return no(error.status === 403 ? "forbidden" : error.status === 404 ? "not_found" : error.status === 422 ? "validation_error" : "unavailable");
}
