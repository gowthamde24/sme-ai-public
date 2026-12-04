/** Instant leads, Activity and Queue (C1's docs/contracts/instant-leads.md, 1 Dec 2026): enquiries that arrive by themselves from a connected place, and what happens next. No phone number or e-mail is in any answer. */
export const SOURCE_KEYS = ["all", "meta_ads", "instagram_dm", "whatsapp", "website", "google_sheets", "portals", "other"] as const;
export type SourceKey = (typeof SOURCE_KEYS)[number];
export const isSourceKey = (v: unknown): v is SourceKey => typeof v === "string" && (SOURCE_KEYS as readonly string[]).includes(v);

export type SourceState = "connected" | "needs_attention" | "not_connected" | "not_available";
/** `pendingCount` (C1, 3 Dec 2026): leads Facebook announced (or a press queued) that are still being read, not stored yet. Only Meta ads and All carry a number (All is the sum); 0 for every other source and for an older API that sends none. */
export type SourceSummary = { key: SourceKey; state: SourceState; count7d: number; countTotal: number; lastAt: string | null; pendingCount: number };
/** `off` = no calls are placed on this system; `test` = made-up results, nobody is dialled. There is no "live" word yet: an unknown one is read as null and nothing is claimed. */
export type CallingMode = "off" | "test" | null;
export type Summary = { sources: SourceSummary[]; waitingFirstCall: number; needsRetry: number; mode: CallingMode; ruleOn: boolean };

export const CALL_STATES = ["not_planned", "waiting", "retry", "called", "stopped"] as const;
export type CallState = (typeof CALL_STATES)[number];
export const isCallState = (v: unknown): v is CallState => typeof v === "string" && (CALL_STATES as readonly string[]).includes(v);
export const CALL_RESULTS = ["connected", "no_answer", "busy", "voicemail", "failed"] as const;
export type CallResult = (typeof CALL_RESULTS)[number];
/** Why a lead is not being called. A reason this list does not hold reads null: the row just says it is not being called. */
export const STOP_REASONS = ["no_phone", "no_consent", "stopped", "duplicate", "erased", "excluded", "refused", "wrong_number", "already_bought", "interested", "attempts_used", "no_channel"] as const;
export type StopReason = (typeof STOP_REASONS)[number];
export const HELD = ["calling_off", "outside_hours", "no_minutes", "rule_paused"] as const;
export type Held = (typeof HELD)[number] | "other";

export type Arrival = {
  id: string;
  leadId: string;
  name: string | null;
  source: SourceKey;
  repeat: boolean;
  receivedAt: string;
  message: string | null;
  call: { state: CallState; at: string | null; result: CallResult | null; reason: StopReason | null };
};
export type Queued = { leadId: string; name: string | null; source: SourceKey; receivedAt: string; group: "waiting_first_call" | "needs_retry"; dueAt: string; attempts: number; lastResult: CallResult | null; held: Held | null };
export type Page<T> = { items: T[]; nextCursor: string | null };
