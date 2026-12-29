/** The six "Needs you" notices about automatic WhatsApp replies and credits (docs/contracts/reply-price.md), one at a time. The last three stand in for `credits_low`. */
export const REPLY_KINDS = ["reply_paid_from_first", "reply_free_80", "reply_free_used", "reply_free_used_add_credits", "reply_credits_low", "reply_credits_empty"] as const;
export type ReplyKind = (typeof REPLY_KINDS)[number];
export const isReplyKind = (v: unknown): v is ReplyKind => (REPLY_KINDS as readonly unknown[]).includes(v);
