import { apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad } from "./shape";

/**
 * "Did they ask not to be called?" (C1, docs/contracts/refusal-to-check.md, 27 Dec 2026): `POST /calls/{call_id}/refusal-answer {answer: "asked" | "fine"}` (Owner, Admin). `asked` puts the number on the do-not-call list (it cannot be
 * taken back); `fine` only ends the question. `onDoNotCall`: true = on the list now; false (with `asked`) = we no longer have their number, nothing was added; null = the same answer was given before.
 */
export type RefusalAnswer = "asked" | "fine";
/** C1 `calls_now` (28 Dec 2026): may automatic calls go to them now, also after the answer. What the screens say is this word, never the answer alone. */
export type CallsNow = "held" | "listed" | "free" | "no_number" | "no_consent";
export const parseCallsNow = (v: unknown): CallsNow | null => (v === "held" || v === "listed" || v === "free" || v === "no_number" || v === "no_consent" ? v : null);
export type RefusalDone = { answer: RefusalAnswer; onDoNotCall: boolean | null; callsNow: CallsNow | null; replayed: boolean };

export async function answerRefusal(token: string, tenantId: string, callId: string, answer: RefusalAnswer): Promise<RefusalDone> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId) || (answer !== "asked" && answer !== "fine")) bad("refusal answer");
  const r = (await apiRequest(`/v1/tenants/${tenantId}/calls/${callId}/refusal-answer`, token, { method: "POST", body: JSON.stringify({ answer }) })) as Record<string, unknown> | null;
  return { answer, onDoNotCall: typeof r?.on_do_not_call === "boolean" ? r.on_do_not_call : null, callsNow: parseCallsNow(r?.calls_now), replayed: r?.replayed === true };
}
