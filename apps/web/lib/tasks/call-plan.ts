/**
 * What a plan that CALLS people must say before anyone approves it (21 Dec 2026, agreed with C1; docs/contracts/tasks.md): who is left out and why, and whether calling is possible at all. Used by the three cards that approve a plan
 * (the Tasks card, the chat's card, the live talk's card). Browser-safe, and tolerant: an unknown code gets the general sentence, never a refused card.
 */
export const SKIP_REASONS = ["erased", "archived", "suppressed", "no_phone", "opted_out", "no_consent", "no_proof_of_request", "enquiry_too_old", "weekly_limit", "prospect_no_ai_call"] as const;
export const BLOCK_REASONS = ["calling_not_on", "telephony_off", "outbound_paused_by_staff", "no_own_number", "usage_not_accepted", "billing_blocked", "complaints_pause", "school_rule"] as const;

/** Can the people of this plan be called now? `reason` is one of BLOCK_REASONS or null (no reason was given). */
export type CallGate = { available: boolean; reason: string | null };
export type SkippedCount = { reason: string; count: number };
export type SkippedPerson = { name: string; reason: string | null };

const CODE = /^[a-z_]{1,40}$/;
const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

/** Only a plan that calls has a gate; null = nothing to check (a WhatsApp plan). An API that does not say is taken as "cannot call": the approve button is never drawn on a guess. */
export function parseCallGate(plan: Record<string, unknown>, channel: string | null): CallGate | null {
  if (channel !== "call" && channel !== "both") return null;
  const available = plan.calls_available === true;
  return { available, reason: !available && typeof plan.calls_blocked_reason === "string" && CODE.test(plan.calls_blocked_reason) ? plan.calls_blocked_reason : null };
}

/** `reason_counts` as a list, the largest first; zero and unusable counts are left out. */
export function parseSkippedCounts(v: unknown): SkippedCount[] {
  if (!isRec(v)) return [];
  return Object.entries(v)
    .flatMap(([reason, count]) => (CODE.test(reason) && typeof count === "number" && Number.isInteger(count) && count > 0 ? [{ reason, count }] : []))
    .sort((a, b) => b.count - a.count);
}

/** `skipped_sample`: `{name, reason}` (an older API sends names only), at most ten. */
export function parseSkippedSample(v: unknown): SkippedPerson[] {
  if (!Array.isArray(v)) return [];
  return v
    .flatMap((x): SkippedPerson[] => {
      const name = typeof x === "string" ? x : isRec(x) && typeof x.name === "string" ? x.name : "";
      const reason = isRec(x) && typeof x.reason === "string" && CODE.test(x.reason) ? x.reason : null;
      return name.trim() !== "" && name.length <= 80 ? [{ name, reason }] : [];
    })
    .slice(0, 10);
}

export const skipKey = (reason: string | null): string => (reason !== null && (SKIP_REASONS as readonly string[]).includes(reason) ? `pc.skip.${reason}` : "pc.skip.other");
export const blockKey = (gate: CallGate): string => (gate.reason !== null && (BLOCK_REASONS as readonly string[]).includes(gate.reason) ? `pc.block.${gate.reason}` : "pc.block.other");
/** The key of the sentence that stands in place of the approve button, or null when the plan can be approved. */
export const blockedKeyOf = (gate: CallGate | null | undefined): string | null => (gate && !gate.available ? blockKey(gate) : null);
