import { BRAND_NAME } from "@/design/brand";
import type { CallRow, CallStatusWord } from "@/lib/api/calls";

import { callCategoryKey, callCodeKey } from "./category-word";

/**
 * The Calls page of design system v6 (owner, 13 Nov 2026): each call has ONE status (Completed, Transferred, No answer, Rejected, Spam, Live) and ONE sentence about what happened. C1 is adding both to `GET /calls` (`status`, `outcome_sentence`);
 * until the API sends them the web derives them from what the call has already (`state`, `outcome`, `category`, `summary_short`, `refuse_reason`, `end_reason`). This file is the one place that mapping lives, so the table, the chips, the counts and
 * the panel always agree. Pure: no request, no words (the sentence parts are keys and values; the page says them in the person's language).
 *
 * THE MAPPING (an API status always wins; the rest is only used when it is absent):
 *   live                                            -> live        (ringing or on the line)
 *   refused, reason blocked_caller                  -> spam        (the caller is on the block list)
 *   refused, any other reason                       -> rejected    (the gate did not let the call happen)
 *   completed and the caller asked for a person (end_reason handover)                   -> asked_person (nobody is transferred; the team calls back)
 *   completed                                       -> completed
 * `cut_short` (an answered call that ended almost at once) comes only from the API: the list does not carry what the caller said, so the web does not guess it.
 * ONE exception to "an API status wins": an API of before 1 Dec 2026 calls a request for a person `transferred` (code `handover`), which was never true: it is read as asked_person.
 *   no_answer, busy, voicemail, failed, cancelled, queued (nobody talked to the assistant) -> no_answer
 */
/** The filter chips and counts, in this order. No chip for `transferred`: nothing produces it (an old link to it shows an empty list). */
export const STATUS_ORDER: readonly CallStatusWord[] = ["completed", "asked_person", "cut_short", "no_answer", "rejected", "spam", "live"];

type Statusable = Pick<CallRow, "state" | "live" | "status" | "refuseReason" | "endReason"> & { outcomeCode?: string | null; quickHangup?: boolean };

/** A call the API marks `quick_hangup` (C1 #1709, app audit item 18: answered and over in under about 5 seconds) is never "Completed" here: it is counted and filtered as "Ended early" (its sentence says "Hung up at once"). The API keeps its own `status`. */
const hungUp = (c: Statusable, s: CallStatusWord): CallStatusWord => (c.quickHangup === true && s === "completed" ? "cut_short" : s);

export function callStatus(c: Statusable): CallStatusWord {
  if (c.status === "transferred" && (c.outcomeCode === "handover" || c.endReason === "handover")) return "asked_person";
  if (c.status) return hungUp(c, c.status);
  if (c.live) return "live";
  if (c.state === "refused") return c.refuseReason === "blocked_caller" ? "spam" : "rejected";
  if (c.state === "completed") return c.endReason === "handover" ? "asked_person" : hungUp(c, "completed");
  return "no_answer";
}

/** The pill's colour: its status, except that a request for a person which somebody has already called back no longer waits (grey, not amber). The word stays. */
export function pillTone(status: CallStatusWord, outcomeCode: string | null | undefined): CallStatusWord {
  return status === "asked_person" && outcomeCode === "asked_person_done" ? "no_answer" : status;
}

/** How many calls are in each status, plus the total ("all"). Every status is present (0 when none), so the chips never jump. */
export function statusCounts(calls: readonly Statusable[]): Record<CallStatusWord | "all", number> {
  const out: Record<CallStatusWord | "all", number> = { all: calls.length, completed: 0, asked_person: 0, cut_short: 0, transferred: 0, no_answer: 0, rejected: 0, spam: 0, live: 0 };
  for (const c of calls) out[callStatus(c)] += 1;
  return out;
}

/**
 * What happened, as a sentence. The API's own `outcome_sentence` is used when it sends one (English, its words). Otherwise, the first that applies:
 *   1. a refused call: "not called" with the reason (kind "refused", the page says it with ph.refused / ph.why.*)
 *   2. the call's short summary (the assistant's one line, at most 140 characters)
 *   3. the category the call came to ("Visit booked", "Interested" ...: outcome.cat.*)
 *   4. the plain result (positive / negative / unclear: outcome.result.*)
 *   5. what the state says (no answer, busy, voicemail, failed, cancelled, in progress ...: ph.state.*)
 */
export type Sentence =
  | { kind: "api"; text: string; code?: string; category?: string; state?: string }
  | { kind: "refused"; reason: string | null }
  | { kind: "summary"; text: string }
  | { kind: "category"; category: string }
  | { kind: "result"; result: string }
  | { kind: "state"; state: string };

export function callSentence(c: Pick<CallRow, "state" | "live" | "outcomeSentence" | "summaryShort" | "category" | "outcome" | "refuseReason"> & { outcomeCode?: string | null }): Sentence {
  if (c.outcomeSentence) return { kind: "api", text: c.outcomeSentence, code: c.outcomeCode ?? undefined, category: c.category ?? undefined, state: c.state };
  if (c.state === "refused") return { kind: "refused", reason: c.refuseReason };
  if (c.summaryShort) return { kind: "summary", text: c.summaryShort };
  if (c.category) return { kind: "category", category: c.category };
  if (c.outcome === "positive" || c.outcome === "negative" || c.outcome === "unclear") return { kind: "result", result: c.outcome };
  return { kind: "state", state: c.state };
}

type W = Readonly<Record<string, string>>;
/** The sentence in words. `why(reason)` is the page's own plain-words reason for a refused call (lib/calls/view.ts refuseWhy + ph.why.*). */
export function sentenceText(s: Sentence, w: W, why: (reason: string | null) => string): string {
  switch (s.kind) {
    case "api": {
      // the API's sentence is English. Its `outcome_code` (always sent since 26 Nov) is worded here in the person's language (`oc.<code>`); an API without the code falls back to the page's words for the category or state, and the English sentence is the last resort
      const coded = s.code ? w[callCodeKey(s.code)] : undefined;
      if (coded) return coded.replaceAll("{brand}", BRAND_NAME); // oc.refused_outbound_paused_by_staff names the product
      const own = (s.category && (w[callCategoryKey(s.category)] ?? w[`ph.cat.${s.category}`])) || (s.state && w[`ph.state.${s.state}`]) || "";
      return own && /^[\x20-\x7E₹…]+$/.test(s.text) && /[^\x00-\x7F]/.test(own) ? own : s.text;
    }
    case "summary":
      return s.text;
    case "refused":
      return (w["ph.refused"] ?? "{why}").replace("{why}", why(s.reason).replaceAll("{brand}", BRAND_NAME));
    case "category":
      return w[callCategoryKey(s.category)] ?? w[`ph.cat.${s.category}`] ?? "";
    case "result":
      return w[`outcome.result.${s.result}`] ?? "";
    case "state":
      return w[`ph.state.${s.state}`] ?? "";
  }
}

/** The pill of a job's good-lead result (C1's qualification.md) uses the existing tones: Good lead green, Not sure amber, Not a fit grey. The word is always there; the colour is never the only sign. */
export const resultTone = (r: "qualified" | "rejected" | "unclear"): "completed" | "asked_person" | "no_answer" => (r === "qualified" ? "completed" : r === "unclear" ? "asked_person" : "no_answer");
