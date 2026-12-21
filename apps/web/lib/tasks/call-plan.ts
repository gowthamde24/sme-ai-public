/**
 * What a plan that CALLS people must say before anyone approves it (21 Dec 2026, agreed with C1; docs/contracts/tasks.md): who is left out and why, and whether calling is possible at all. Used by the three cards that approve a plan
 * (the Tasks card, the chat's card, the live talk's card). The API's closed codes become the KEYS of our words here, where the answer is read, so a card only looks the word up and carries no list of codes. Browser-safe, and
 * tolerant: an unknown code gets the general sentence, never a refused card.
 */
export const SKIP_REASONS = ["erased", "archived", "suppressed", "no_phone", "opted_out", "no_consent", "no_proof_of_request", "enquiry_too_old", "weekly_limit", "prospect_no_ai_call"] as const;
export const BLOCK_REASONS = ["calling_not_on", "telephony_off", "outbound_paused_by_staff", "no_own_number", "usage_not_accepted", "billing_blocked", "complaints_pause", "school_rule"] as const;

/** `word` = the key of the reason in our words (`pc.skip.*`). */
export type SkippedCount = { word: string; count: number };
export type SkippedPerson = { name: string; word: string | null };

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

export const skipKey = (reason: unknown): string => `pc.skip.${(SKIP_REASONS as readonly unknown[]).includes(reason) ? String(reason) : "other"}`;

/**
 * The key of the sentence that stands in place of the approve button (`pc.block.*`), or null when the plan can be approved. Only a plan that calls can be blocked by calling; an API that does not say `calls_available: true` is taken as
 * "cannot call": the approve button is never drawn on a guess.
 */
export function callBlock(plan: Record<string, unknown>, channel: unknown): string | null {
  if ((channel !== "call" && channel !== "both") || plan.calls_available === true) return null;
  const reason = plan.calls_blocked_reason;
  return `pc.block.${(BLOCK_REASONS as readonly unknown[]).includes(reason) ? String(reason) : "other"}`;
}

/** `reason_counts` as a list, the largest first; reasons we have no word for are one line together, zero and unusable counts are left out. */
export function parseSkippedCounts(v: unknown): SkippedCount[] {
  const by = new Map<string, number>();
  for (const [reason, n] of Object.entries(isRec(v) ? v : {})) if (typeof n === "number" && Number.isInteger(n) && n > 0) by.set(skipKey(reason), (by.get(skipKey(reason)) ?? 0) + n);
  return [...by].map(([word, count]) => ({ word, count })).sort((a, b) => b.count - a.count);
}

/** `skipped_sample`: `{name, reason}` (an older API sends names only), at most ten. */
export function parseSkippedSample(v: unknown): SkippedPerson[] {
  return (Array.isArray(v) ? v : [])
    .flatMap((x): SkippedPerson[] => {
      const name = typeof x === "string" ? x : isRec(x) && typeof x.name === "string" ? x.name : "";
      return name.trim() !== "" && name.length <= 80 ? [{ name, word: isRec(x) && typeof x.reason === "string" ? skipKey(x.reason) : null }] : [];
    })
    .slice(0, 10);
}
