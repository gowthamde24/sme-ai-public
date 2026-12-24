import { rentHavePaise, rentOverdue, dueParts, type RentDue as NextRent } from "@/lib/billing/rent-due";
import { formatRupeesShort } from "@/lib/money";

import { Card } from "../Card";
import { dayText } from "../date-words";
import { makeT, type Words } from "../words";
import { ProgressBar } from "./Bars";
import { rentSentence } from "./RentDue";

/**
 * "Next payment for your phone number" (23 Dec 2026): how much of it the balance covers today, as a bar with a true maximum (the API's own amount), and one sentence with the day: what to add, or, calmly, that the balance covers it.
 * The API adds up the numbers that renew on the earliest day, so a shop with two numbers on the same day sees both in the amount. A shop without a number that renews has no such payment and the card is not drawn.
 */
export function NextPayment({ next, lang, words, minRupees = null, now, children }: { /** more lines under the sentence (NextPayments) */ children?: React.ReactNode; next: NextRent; lang: string; words: Words; minRupees?: number | null; now?: Date }) {
  const t = makeT(words);
  const short = next.shortfallPaise > 0;
  const { y, m, d } = dueParts(next.dueOn);
  const rent = formatRupeesShort(next.duePaise);
  const have = t("cr.next.have", { have: formatRupeesShort(rentHavePaise(next)), rent });
  return (
    <Card aria-labelledby="cr-next" headingId="cr-next" title={t("cr.next.title")} data-part="next-payment" data-covered={short ? "no" : "yes"}>
      <p className="m-0 mb-2 text-[15px] font-semibold text-ink">{have}</p>
      <ProgressBar labelledBy="cr-next" value={rentHavePaise(next) / 100} max={next.duePaise / 100} text={have} tone={short ? "fill-brand-edge" : "fill-ink"} />
      {short ? (
        <p role="status" data-part="rent-due" className="m-0 mt-2 text-[15px] font-semibold text-ink">{rentSentence(next, lang, words, minRupees, now)}</p>
      ) : (
        <p data-part="rent-covered" className="m-0 mt-2 text-[15px] text-muted">{t(rentOverdue(next, now) ? "cr.next.ok.past" : "cr.next.ok", { rent, date: dayText(lang, y, m, d, { month: "long" }) })}</p>
      )}
      {children}
    </Card>
  );
}
