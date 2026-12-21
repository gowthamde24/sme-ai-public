import { ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseTask } from "./tasks";
import { int, isRec, list, nstr, rec, uuid, word } from "./shape";
import type { TaskLang } from "@/lib/tasks/types";
import type { VisitAdded, VisitError, VisitPerson, VisitSettings } from "@/lib/visit-list/types";

/**
 * The visit list routes (C1's contract of 21 Dec 2026; docs/contracts/visit-lists.md). SERVER ONLY, with the signed-in person's own token. A 404 on the settings means the part is switched off: nothing is drawn.
 * Making the list calls nobody: `planVisitList` gives an ordinary Task that waits for the Owner's approval.
 */
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("Unexpected workspace id.");
  return `/v1/tenants/${tenantId}/visit-lists`;
};
const DAY = /^\d{4}-\d{2}-\d{2}$/;

export function parseVisitSettings(json: unknown): VisitSettings {
  const x = rec(json, "visit list settings");
  return { statement: nstr(x.statement, "statement", 600), statementLanguage: word(x.statement_language, "statement_language", 8), statementVersion: nstr(x.statement_version, "statement_version", 60), maxPeople: int(x.max_people, "max_people", 1, 1000), days: int(x.days, "days", 1, 60) };
}
export function parseVisitAdded(json: unknown): VisitAdded {
  const x = rec(json, "visit list");
  return {
    listId: uuid(x.list_id, "list_id"),
    added: int(x.added, "added", 0, 1000),
    leftOut: list(x.left_out ?? [], "left_out", 1000).flatMap((r) => (isRec(r) && typeof r.row === "number" && Number.isInteger(r.row) && r.row >= 0 && typeof r.reason === "string" ? [{ row: r.row, reason: r.reason }] : [])),
    callUntil: typeof x.call_until === "string" && DAY.test(x.call_until) ? x.call_until : null,
  };
}

/** null = the part is switched off (404). Any other failure is thrown. */
export async function readVisitSettings(token: string, tenantId: string, language: string): Promise<VisitSettings | null> {
  try {
    return parseVisitSettings(await apiRequest(`${base(tenantId)}/settings?language=${encodeURIComponent(language)}`, token));
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return null;
    throw error;
  }
}

/** `POST /visit-lists`: the person ticked the statement that was shown (its version and language go back, so the stored text is the one they saw). The same `listId` again answers the first result. */
export async function addVisitList(token: string, tenantId: string, input: { listId: string; statementVersion: string; statementLanguage: string; people: readonly VisitPerson[] }): Promise<VisitAdded> {
  if (!isCanonicalUuid(input.listId)) throw new ApiContractError("list id");
  const body = { list_id: input.listId, confirmed: true, statement_version: input.statementVersion, statement_language: input.statementLanguage, people: input.people.map((p) => ({ name: p.name, phone: p.phone, visited_on: p.visitedOn, asked_about: p.askedAbout })) };
  return parseVisitAdded(await apiRequest(base(tenantId), token, { method: "POST", body: JSON.stringify(body) }));
}

/** `POST /visit-lists/{id}/plan`: the call plan for the list, as a Task that waits for the Owner. Answers its id. */
export async function planVisitList(token: string, tenantId: string, listId: string, language: TaskLang): Promise<string> {
  if (!isCanonicalUuid(listId)) throw new ApiContractError("list id");
  return parseTask(await apiRequest(`${base(tenantId)}/${listId}/plan`, token, { method: "POST", body: JSON.stringify({ language }) })).id;
}

export function visitErrorOf(error: unknown): VisitError {
  if (!(error instanceof ApiRequestError)) return "down";
  if (error.code === "consent_required") return "consent";
  if (error.code === "statement_changed") return "changed";
  if (error.code === "workspace_read_only") return "read_only";
  return error.status === 404 ? "not_available" : error.status === 403 ? "forbidden" : error.status === 422 ? "invalid" : "down";
}
