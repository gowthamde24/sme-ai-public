import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { ANSWER_MAX, answerQuestion, listQuestions, questionNotNeeded, type OpenQuestion, type SavedAnswer } from "@/lib/api/not-answered";
import { couldNotAnswer } from "@/lib/screens/flag";

/** Where "Questions I couldn't answer" comes from: `mock` = two made-up questions (nothing is kept), `1` = the API, off = the card is not there. SERVER ONLY. */
export type NotAnsweredFail = "empty" | "not_allowed" | "personal" | "notes_full" | "changed" | "gone" | "forbidden" | "read_only" | "down";
export type Saved<T> = { ok: true; data: T } | { ok: false; error: NotAnsweredFail };

const MOCK: OpenQuestion[] = [
  { id: "00000000-0000-4000-8000-0000000000a1", question: "మీ షాప్ దగ్గర కార్ పార్కింగ్ ఉందా?", topic: "car parking", times: 3, askedAt: "2026-12-24T10:20:00+00:00", sources: ["call", "whatsapp"], aboutPrice: false, note: null },
  { id: "00000000-0000-4000-8000-0000000000a2", question: "How much do you charge for blouse stitching?", topic: "blouse stitching charge", times: 1, askedAt: "2026-12-23T06:05:00+00:00", sources: ["call"], aboutPrice: true, note: null },
];

/** null = the card is not drawn (off, or the API does not have it switched on). */
export async function readQuestions(token: string, tenantId: string): Promise<{ mock: boolean; items: OpenQuestion[] } | "down" | null> {
  const mode = couldNotAnswer();
  if (mode === "off") return null;
  if (mode === "mock") return { mock: true, items: MOCK };
  try {
    return { mock: false, items: await listQuestions(token, tenantId) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return error instanceof ApiRequestError && error.status === 404 ? null : "down";
  }
}

const refusal = (error: unknown): NotAnsweredFail => {
  if (!(error instanceof ApiRequestError)) return "down";
  if (error.code === "answer_not_allowed") return "not_allowed";
  if (error.code === "notes_full") return "notes_full";
  if (error.code === "not_for_schools") return "personal";
  if (error.code === "context_changed") return "changed";
  if (error.code === "workspace_read_only") return "read_only";
  if (error.status === 404) return "gone";
  if (error.status === 403) return "forbidden";
  return error.status === 422 ? "empty" : "down";
};
async function asked<T>(act: () => Promise<T>): Promise<Saved<T>> {
  try {
    return { ok: true, data: await act() };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { ok: false, error: refusal(error) };
  }
}

export async function saveAnswer(token: string, tenantId: string, id: string, answer: string, language: string): Promise<Saved<SavedAnswer>> {
  const text = answer.trim();
  if (text.length < 2 || text.length > ANSWER_MAX) return { ok: false, error: "empty" };
  const mode = couldNotAnswer();
  if (mode === "off") return { ok: false, error: "down" };
  if (mode === "mock") return { ok: true, data: { question: MOCK.find((q) => q.id === id)?.question ?? "", answer: text, calls: "yes" } };
  return asked(() => answerQuestion(token, tenantId, id, text, language));
}
export async function dropQuestion(token: string, tenantId: string, id: string): Promise<Saved<null>> {
  const mode = couldNotAnswer();
  if (mode === "off") return { ok: false, error: "down" };
  return mode === "mock" ? { ok: true, data: null } : asked(async () => (await questionNotNeeded(token, tenantId, id), null));
}
