import { isCanonicalUuid } from "@/lib/api/crm";
import { COPY_RULES, GENDERS, type AnsweredLines, type CopyInput, type CopyStart } from "@/lib/employees/copy";
import type { AnswerResult, JobAnswer, JobQuestion } from "@/lib/employees/questions";
import type { Employee } from "@/lib/employees/types";
import { displayNumber } from "@/lib/phone-picker/types";

import { ApiAuthError, ApiContractError, ApiRequestError, apiRequest } from "./client";
import { parseEmployee } from "./employees";
import { bool, int, nstr, oneOf, optStr, readRows, rec, str, uuid } from "./shape";

/**
 * A copy of the main assistant and who answers which number (C1; docs/contracts/employees.md; API flag EMPLOYEE_COPY, 404 while off). SERVER ONLY, with the person's own token.
 *   GET/POST /employees/copy   PUT /employees/{id}/copy   GET /employees/lines   PUT /employees/lines/{phone_number_id}
 */
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/employees`;
};
const id = (v: string): string => {
  if (!isCanonicalUuid(v)) throw new ApiContractError("id");
  return v;
};

export function parseCopyStart(json: unknown): CopyStart {
  const x = rec(json, "employee copy");
  const main = rec(x.main, "main");
  const names = rec(x.names, "names");
  const list = (v: unknown) => readRows(v, "names", (n) => nstr(n, "name", 60), 10);
  return {
    main: { id: uuid(main.id, "main id"), name: nstr(main.name, "main name", 60), gender: GENDERS.find((g) => g === main.gender) ?? null },
    language: str(x.language, "language", 10),
    businessType: optStr(x.business_type, "business_type", 60) ?? "",
    gender: oneOf(x.gender, GENDERS, "gender"),
    names: { female: list(names.female), male: list(names.male) },
    voices: readRows(x.voices, "voices", (row) => {
      const v = rec(row, "voice");
      return { id: nstr(v.id, "voice id", 60), name: nstr(v.name, "voice name", 60), gender: oneOf(v.gender, GENDERS, "voice gender"), language: str(v.language, "voice language", 10), suggested: v.suggested === true };
    }, 200),
    // a rule word this screen does not know is left out: it has no words for it
    rules: readRows(x.rules, "rules", (r) => str(r, "rule", 40), 20).flatMap((r) => COPY_RULES.filter((known) => known === r)),
    questions: x.questions === true,
  };
}
export function parseLines(json: unknown): AnsweredLines {
  const x = rec(json, "lines");
  return {
    lines: readRows(x.lines, "lines", (row) => {
      const l = rec(row, "line");
      return { id: uuid(l.id, "line id"), display: displayNumber(nstr(l.number, "number", 30)), employeeId: l.employee_id === null ? null : uuid(l.employee_id, "employee_id"), answering: bool(l.answering, "answering"), ...(typeof l.calls_on === "boolean" ? { callsOn: l.calls_on } : {}) };
    }),
    callsAtOnce: int(x.calls_at_once, "calls_at_once", 0, 1000),
  };
}

/** What the form starts with; null while the API does not have it (404): the page then draws the older wizard. */
export async function getCopyStart(token: string, tenantId: string): Promise<CopyStart | null> {
  try {
    return parseCopyStart(await apiRequest(`${base(tenantId)}/copy`, token));
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return null;
    throw error;
  }
}
const own = (c: CopyInput): Record<string, unknown> => ({ name: c.name, gender: c.gender, ...(c.voiceId ? { voice_id: c.voiceId } : {}), ...(c.job ? { job: c.job } : {}), never_say: c.neverSay, rules: c.rules });
export async function createCopy(token: string, tenantId: string, employeeId: string, input: CopyInput): Promise<Employee> {
  return parseEmployee(await apiRequest(`${base(tenantId)}/copy`, token, { method: "POST", body: JSON.stringify({ id: id(employeeId), ...own(input) }) }));
}
export async function updateCopy(token: string, tenantId: string, employeeId: string, input: CopyInput): Promise<Employee> {
  return parseEmployee(await apiRequest(`${base(tenantId)}/${id(employeeId)}/copy`, token, { method: "PUT", body: JSON.stringify(own(input)) }));
}
/** At most three questions this job needs and the business has not told (EMPLOYEE_QUESTIONS; 404 while off). */
export async function getJobQuestions(token: string, tenantId: string, job: string, language: string): Promise<JobQuestion[]> {
  const x = rec(await apiRequest(`${base(tenantId)}/copy/questions`, token, { method: "POST", body: JSON.stringify({ job, language }) }), "job questions");
  return readRows(x.questions, "questions", (row) => {
    const q = rec(row, "question");
    return { code: nstr(q.code, "code", 30), kind: oneOf(q.kind, ["text", "price"] as const, "kind"), question: nstr(q.question, "question", 200), example: str(q.example, "example", 200) };
  }, 3);
}
const CALLS = ["yes", "price_list", "no_room", "unknown"] as const;
/** The answers go to the shared notes, a price to What you sell. The same answers again change nothing. */
export async function saveJobAnswers(token: string, tenantId: string, answers: readonly JobAnswer[], language: string): Promise<AnswerResult[]> {
  const x = rec(await apiRequest(`${base(tenantId)}/copy/answers`, token, { method: "POST", body: JSON.stringify({ answers, language }) }), "job answers");
  return readRows(x.results, "results", (row) => {
    const r = rec(row, "result");
    return { code: nstr(r.code, "code", 30), saved: bool(r.saved, "saved"), reason: r.reason === null ? null : str(r.reason, "reason", 40), calls: CALLS.find((c) => c === r.calls) ?? null };
  }, 3);
}
export const getAnsweredLines = async (token: string, tenantId: string): Promise<AnsweredLines> => parseLines(await apiRequest(`${base(tenantId)}/lines`, token));
/** The same for a page: null when the API does not have it or it cannot be read. Never throws except for a lost session. */
export async function readAnsweredLines(token: string, tenantId: string): Promise<AnsweredLines | null> {
  try {
    return await getAnsweredLines(token, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}
/** Who answers a number from the next call on; null = the main assistant. The answer is the whole list as it is now. */
export async function setAnsweredBy(token: string, tenantId: string, lineId: string, employeeId: string | null): Promise<AnsweredLines> {
  return parseLines(await apiRequest(`${base(tenantId)}/lines/${id(lineId)}`, token, { method: "PUT", body: JSON.stringify({ employee_id: employeeId === null ? null : id(employeeId) }) }));
}
