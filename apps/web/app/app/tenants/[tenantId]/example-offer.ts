import type { ResultsView } from "@/components/v2/app/today/v6/results-data";
import type { AnswerWord } from "@/lib/assistant-status/answer-word";

/**
 * Today's "See how it works with example data / Load example data" offer (planner, 23 Dec 2026: it showed at the foot of a LIVE shop with real calls). Offered ONLY while the shop has no real activity at all, from facts Today
 * already reads (no read of its own):
 *   - the assistant is known NOT live (the header's word: "line_on" or "not_live"; "ready" is live OR unknown, "paused" was live);
 *   - the calls list is read and has no real call (`realCall`: taken BEFORE quick hang-ups are dropped, so a caller who hung up at once still counts; test calls do not; null = not read);
 *   - no new leads: the menu's count of NEW leads is 0 (null = not known) and this week's results, where they were read, are empty. Not all-time leads: older leads already opened do not count here.
 * Anything unknown = no offer. Example data that is already loaded is not decided here: its Remove stays (the caller keeps it).
 */
export function quietShop(f: { answer: AnswerWord | null; realCall: boolean | null; newLeads: number | null; results: ResultsView | null }): boolean {
  if (f.answer !== "line_on" && f.answer !== "not_live") return false;
  if (f.realCall !== false) return false;
  if (f.newLeads !== 0) return false;
  if (f.results !== null && (f.results.unread === true || f.results.stages.some((s) => s.value > 0))) return false;
  return true;
}

/** Whether the banner is drawn: loaded example data ALWAYS (its Remove must stay reachable); the offer only for a business type that has example data (`offerable`) and a quiet shop. No status read = no banner. */
export const showExample = (sample: { loaded: boolean } | null, offerable: boolean, quiet: boolean): boolean => sample !== null && (sample.loaded || (offerable && quiet));

/**
 * What the example strip draws: the banner (`showExample`), else only the result of the last press when there is one (planner review, 23 Dec 2026: "Remove example data" in a shop that is no longer quiet took the banner, and
 * with it the "removed, n kept" line, away), else nothing.
 */
export const exampleStrip = (show: boolean, notice: string | null): "banner" | "result" | null => (show ? "banner" : notice !== null ? "result" : null);
