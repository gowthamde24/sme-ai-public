import type { ResultsView } from "@/components/v2/app/today/v6/results-data";
import type { AnswerWord } from "@/lib/assistant-status/answer-word";

/**
 * Today's "See how it works with example data / Load example data" offer (planner, 23 Dec 2026: it showed at the foot of a LIVE shop with real calls). Offered ONLY while the shop has no real activity at all, from facts Today
 * already reads (no read of its own):
 *   - the assistant is known NOT live (the header's word: "line_on" or "not_live"; "ready" is live OR unknown, "paused" was live);
 *   - the calls list is read and has no real call (test calls are already left out of it; null = not read);
 *   - no leads: the menu's numbers say 0 new leads (null = not known), and this week's results, where they were read, are empty.
 * Anything unknown = no offer. Example data that is already loaded is not decided here: its Remove stays (the caller keeps it).
 */
export function quietShop(f: { answer: AnswerWord | null; calls: readonly string[] | null; newLeads: number | null; results: ResultsView | null }): boolean {
  if (f.answer !== "line_on" && f.answer !== "not_live") return false;
  if (f.calls === null || f.calls.length > 0) return false;
  if (f.newLeads !== 0) return false;
  if (f.results !== null && (f.results.unread === true || f.results.stages.some((s) => s.value > 0))) return false;
  return true;
}

/** Whether the banner is drawn: loaded example data ALWAYS (its Remove must stay reachable); the offer only for a business type that has example data (`offerable`) and a quiet shop. No status read = no banner. */
export const showExample = (sample: { loaded: boolean } | null, offerable: boolean, quiet: boolean): boolean => sample !== null && (sample.loaded || (offerable && quiet));
