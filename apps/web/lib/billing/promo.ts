/** "Have a code?": the answers the Billing page shows (C1's closed reasons, plus ok, again and failed). Pure and small. */
export const PROMO_REASONS = ["unknown_code", "paused", "not_started", "expired", "used_up", "already_used", "not_for_this_business", "too_many_tries"] as const;
export const PROMO_ANSWERS = ["ok", "again", ...PROMO_REASONS, "failed"] as const;
export type PromoAnswer = (typeof PROMO_ANSWERS)[number];
export const promoAnswerOf = (v: unknown): PromoAnswer | null => (typeof v === "string" && (PROMO_ANSWERS as readonly string[]).includes(v) ? (v as PromoAnswer) : null);
/** The words key of an answer. */
export const promoKey = (a: PromoAnswer): string => (a === "ok" ? "promo.ok" : a === "again" ? "promo.ok.again" : `promo.no.${a}`);
