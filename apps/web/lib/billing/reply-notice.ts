import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { dayText } from "@/components/v2/app/date-words";
import { makeT } from "@/components/v2/app/words";

import { PLAN_FACTS } from "@/lib/site/plans";

import type { ReplyKind } from "./reply-kinds";

/**
 * A reply notice's title and sentence in the person's language (`rn.<kind>.t` / `.d`), from the API's `ref`: `used|free_limit|price_credits_per_100|wallet_credits|resets_on`. SERVER ONLY. Without a paid number the answer's free amount is 0: what a paid number would give is then the site's own fact. A `ref` that does not read = nothing: the card
 * then keeps the API's own words. What the credit notices say about calls is what the phone does (migration 991700): with less than a minute's credits the assistant places no call; it still takes calls until a small debt is reached, then none.
 */
export function replyNotice(kind: ReplyKind, ref: string | undefined, lang: Lang): { customer: string; summary: string } | Record<string, never> {
  const p = /^(\d{1,9})\|(\d{1,9})\|(\d{1,9}(?:\.\d+)?)\|(-?\d{1,12}(?:\.\d+)?)\|(\d{4})-(\d{2})-(\d{2})$/.exec(ref ?? "");
  if (!p) return {};
  const num = (s: string) => Number(s).toLocaleString("en-IN", { maximumFractionDigits: 2 });
  const t = makeT(wordsFor(lang, [`rn.${kind}.`]));
  const v = { used: num(p[1]), free: num(Number(p[2]) > 0 ? p[2] : String(PLAN_FACTS.freeReplies)), price: num(p[3]), credits: num(p[4]), date: dayText(lang, Number(p[5]), Number(p[6]), Number(p[7]), { month: "long" }) };
  return { customer: t(`rn.${kind}.t`, v), summary: t(`rn.${kind}.d`, v) };
}
