import type { ReactNode } from "react";

import type { ReplyPrice } from "@/lib/api/reply-price";

import { Card } from "../Card";
import { dayText } from "../date-words";
import { makeT, type Words } from "../words";

/** Whole credits as they are, a part of a credit with at most two decimals; Indian grouping. */
const num = (n: number): string => n.toLocaleString("en-IN", { maximumFractionDigits: 2 });

/** From here the credits left and "Add credits" are shown: everything from now on, or soon, is charged. */
const paysSoon = (r: ReplyPrice): boolean => !r.hasPaidNumber || r.used >= r.freeLimit * 0.8;

/**
 * What automatic replies cost this month, in a few calm lines (29 Dec 2026): how many of the free ones are used, what comes after them and when they start again; once they are used, what was taken; without a paid number, that they are
 * charged from the first one. From 80 % of the free ones on: the credits left and the way to add some (`add`: the page's own button; null = this person cannot add). Server markup; every number is the API's.
 */
export function ReplyPriceLines({ price, words, lang, add = null }: { price: ReplyPrice; words: Words; lang: string; add?: ReactNode }) {
  const t = makeT(words);
  const [y, m, d] = price.resetsOn.split("-").map(Number);
  const over = price.used >= price.freeLimit;
  const v = { used: num(price.used), free: num(price.freeLimit), price: num(price.per100), charged: num(price.charged), credits: num(price.credits), date: dayText(lang, y, m, d, { month: "long" }) };
  const soon = paysSoon(price);
  const state = !price.hasPaidNumber ? "no-number" : over ? "over" : "free";
  return (
    <div data-part="reply-price" data-state={state} className="flex flex-col gap-1 text-[15px] text-ink">
      {state === "no-number" ? <p className="m-0">{t("rp.nonumber", v)}</p> : <p className="m-0 font-semibold">{t(over ? "rp.over" : "rp.used", v)}</p>}
      {state === "no-number" ? null : (
        <p className="m-0 text-muted">
          {t(over ? "rp.now" : "rp.then", v)} {t("rp.again", v)}
        </p>
      )}
      {state !== "free" && price.used > 0 ? <p data-part="reply-charged" className="m-0">{t("rp.charged", v)}</p> : null}
      {soon ? (
        <div data-part="reply-credits" className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-3 border-t border-line pt-3">
          <p className="m-0 min-w-0 flex-1 basis-52">
            <span className="font-semibold">{t("rp.left", v)}</span>
            {price.lowCredits ? <span data-part="reply-low"> {t("rp.low", v)}</span> : null}
          </p>
          {add}
        </div>
      ) : null}
    </div>
  );
}

/** The same lines as a card of the Billing page. */
export function ReplyPriceCard(props: React.ComponentProps<typeof ReplyPriceLines>) {
  return (
    <Card aria-labelledby="rp-h" headingId="rp-h" title={props.words["ar.title"]}>
      <ReplyPriceLines {...props} />
    </Card>
  );
}
