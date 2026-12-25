import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/** Questions the assistant could not answer (docs/contracts/could-not-answer.md; C1's `/ai-assistant/questions`): the list and the two moves. Owner and Admin. Everything that comes back is checked. SERVER ONLY. */
export type AskedFrom = "call" | "whatsapp";
export type OpenQuestion = { id: string; question: string; topic: string | null; times: number; askedAt: string; sources: AskedFrom[]; aboutPrice: boolean; /** why an answered question is back */ note: "answer_gone" | "asked_again" | null };
/** Can a call tell the answer now? `price_list`: calls say amounts from the price list only; `no_room`: the notes are too long for a call. */
export type OnCalls = "yes" | "price_list" | "no_room" | "unknown";
export type SavedAnswer = { question: string; answer: string; calls: OnCalls };
export const ANSWER_MAX = 300;
export const QUESTIONS_MAX = 20;

const record = (v: unknown): Record<string, unknown> | null => (typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : null);
const bad = (): never => {
  throw new ApiContractError("Unexpected questions response.");
};

function parseQuestion(v: unknown): OpenQuestion {
  const o = record(v);
  if (!o || typeof o.id !== "string" || !isCanonicalUuid(o.id) || typeof o.question !== "string" || !o.question || typeof o.asked_at !== "string" || Number.isNaN(Date.parse(o.asked_at)) || !Number.isInteger(o.times) || !Array.isArray(o.sources)) return bad();
  return {
    id: o.id,
    question: o.question,
    topic: typeof o.topic === "string" && o.topic ? o.topic : null,
    times: o.times as number,
    askedAt: o.asked_at,
    sources: (["call", "whatsapp"] as const).filter((s) => (o.sources as unknown[]).includes(s)),
    aboutPrice: o.about_price === true,
    note: o.note === "answer_gone" || o.note === "asked_again" ? o.note : null,
  };
}
export function parseQuestions(json: unknown): OpenQuestion[] {
  const items = record(json)?.items;
  return Array.isArray(items) ? items.slice(0, QUESTIONS_MAX).map(parseQuestion) : bad();
}
export function parseSaved(json: unknown): SavedAnswer {
  const o = record(json);
  if (!o || typeof o.question !== "string" || typeof o.answer !== "string") return bad();
  return { question: o.question, answer: o.answer, calls: o.calls === "yes" || o.calls === "price_list" || o.calls === "no_room" ? o.calls : "unknown" };
}

// two helpers, not one with an optional id: the check of the web's calls against the API's routes (audit:api-calls) reads each address as it is written
const listPath = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/ai-assistant/questions`;
};
const actPath = (tenantId: string, id: string, act: "answer" | "not-needed"): string => {
  if (!isCanonicalUuid(id)) throw new ApiContractError("id");
  return `${listPath(tenantId)}/${id}/${act}`;
};
export const listQuestions = async (token: string, tenantId: string): Promise<OpenQuestion[]> => parseQuestions(await apiRequest(listPath(tenantId), token));
export const answerQuestion = async (token: string, tenantId: string, id: string, answer: string, language: string): Promise<SavedAnswer> => parseSaved(await apiRequest(actPath(tenantId, id, "answer"), token, { method: "POST", body: JSON.stringify({ answer, language }) }));
export async function questionNotNeeded(token: string, tenantId: string, id: string): Promise<void> {
  await apiRequest(actPath(tenantId, id, "not-needed"), token, { method: "POST" });
}
