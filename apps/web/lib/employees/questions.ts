/**
 * Questions made from the job of a new employee (docs/contracts/employees.md, "Questions made from the job"; API flag EMPLOYEE_QUESTIONS). The API names at most three from a closed list; an answer belongs to the whole business, never to one customer.
 */
export type JobQuestion = { readonly code: string; readonly kind: "text" | "price"; readonly question: string; readonly example: string };
export type JobAnswer = { readonly code: string; readonly answer: string } | { readonly code: string; readonly item: string; readonly rupees: number };
/** `calls`: does the next call say it? "price_list" = the amount in it stays out (calls say amounts from What you sell only), "no_room" = the notes are too long for a call. */
export type AnswerResult = { readonly code: string; readonly saved: boolean; readonly reason: string | null; readonly calls: "yes" | "price_list" | "no_room" | "unknown" | null };

const CODE = /^[a-z_]{1,30}$/;
/** What the browser sent, checked again; null = not what the contract takes. */
export function checkedAnswers(v: unknown): JobAnswer[] | null {
  if (!Array.isArray(v) || v.length < 1 || v.length > 3) return null;
  const out: JobAnswer[] = [];
  for (const a of v as Record<string, unknown>[]) {
    if (typeof a !== "object" || a === null || typeof a.code !== "string" || !CODE.test(a.code)) return null;
    if (typeof a.item === "string" && a.item.trim() !== "" && a.item.length <= 120 && Number.isInteger(a.rupees) && (a.rupees as number) >= 1 && (a.rupees as number) <= 100_000_000) out.push({ code: a.code, item: a.item.trim(), rupees: a.rupees as number });
    else if (typeof a.answer === "string" && a.answer.trim() !== "" && a.answer.length <= 300) out.push({ code: a.code, answer: a.answer.trim() });
    else return null;
  }
  return out;
}
