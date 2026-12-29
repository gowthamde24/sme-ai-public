import { ApiAuthError, ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad, bool, int, rec, str } from "./shape";

/**
 * What the assistant's automatic WhatsApp replies cost this month (29 Dec 2026): `GET /v1/tenants/{t}/billing/auto-replies`. SERVER ONLY, with the person's own token. Every number the screens say is from this
 * answer; `enabled: false` (the API's switch is off), an API without the route, or an answer that does not add up = null, and the screens say nothing at all about a price.
 */
export type ReplyPrice = { /** free places used this month, never more than `freeLimit`; what was charged is `charged` */ used: number; freeLimit: number; hasPaidNumber: boolean; /** YYYY-MM-DD */ resetsOn: string; per100: number; charged: number; /** the credits left (may be below zero) */ credits: number; lowCredits: boolean };

const amount = (v: unknown, what: string, min = 0): number => (typeof v === "number" && Number.isFinite(v) && v >= min && v <= 1e10 ? v : bad(what));

export function parseReplyPrice(json: unknown): ReplyPrice | null {
  const x = rec(json, "auto-replies");
  if (!bool(x.enabled, "enabled")) return null;
  const resetsOn = str(x.resets_on, "resets_on", 10);
  if (!/^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/.test(resetsOn)) bad("resets_on");
  return { used: int(x.used, "used"), freeLimit: int(x.free_limit, "free_limit"), hasPaidNumber: bool(x.has_paid_number, "has_paid_number"), resetsOn, per100: amount(x.price_credits_per_100, "price_credits_per_100"), charged: amount(x.charged_credits, "charged_credits"), credits: amount(x.wallet_credits, "wallet_credits", -1e10), lowCredits: bool(x.low_credits, "low_credits") };
}

/** Null whenever there is nothing sure to say; only a rejected session is passed on (the page sends that person to sign in). */
export async function readReplyPrice(accessToken: string, tenantId: string): Promise<ReplyPrice | null> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  try {
    return parseReplyPrice(await apiRequest(`/v1/tenants/${tenantId}/billing/auto-replies`, accessToken));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}
