import { asRentDue, type PaymentsDue } from "@/lib/billing/payments-due";
import { dueParts, rentHavePaise, rentToAddPaise, type RentDue } from "@/lib/billing/rent-due";
import { formatRupeesShort } from "@/lib/money";

import { Card } from "../Card";
import { dayText } from "../date-words";
import { makeT, type Words } from "../words";
import { ProgressBar } from "./Bars";
import { NextPayment } from "./NextPayment";

/**
 * "Next payments" (23 Dec 2026, the API's `payments_due`): the sum needed for the next 7 days, how much of it is in the balance, what to add, and the next date after that. With nothing in those 7 days it is the first later
 * day. One day with phone numbers only reads as the card always did (NextPayment). When the API says that it could not read everything, nothing is called covered: the card says so, and still says what is missing for
 * the part that is known. The API's own sums; the web adds nothing.
 */
export function NextPayments({ due, fallback, lang, words, minRupees = null, now }: { due: PaymentsDue; /** the phone number's next payment from the older fields */ fallback: RentDue | null; lang: string; words: Words; minRupees?: number | null; now?: Date }) {
  const t = makeT(words);
  const day = (iso: string) => {
    const { y, m, d } = dueParts(iso);
    return dayText(lang, y, m, d, { month: "long" });
  };
  const main = due.soon ?? due.later;
  const unread = due.complete ? null : <p role="status" data-part="payments-unread" className="m-0 mt-2 text-[15px] text-muted">{t("cr.pay.unread")}</p>;
  if (main === null || (!due.complete && main.shortfallPaise === 0)) {
    if (unread) return <Card aria-labelledby="cr-next" headingId="cr-next" title={t("cr.pay.title")} data-part="next-payment" data-covered="unknown">{unread}</Card>;
    return fallback ? <NextPayment next={fallback} lang={lang} words={words} minRupees={minRupees} now={now} /> : null;
  }
  const next = asRentDue(main);
  const oneDay = main.dueOn === main.lastDueOn;
  const after = due.soon && due.later ? <p data-part="payment-after" className="m-0 mt-2 text-[15px] text-muted">{t("cr.pay.after", { rent: formatRupeesShort(due.later.paise), date: day(due.later.dueOn) })}</p> : null;
  if (oneDay && main.kinds.every((k) => k === "number")) return <NextPayment next={next} lang={lang} words={words} minRupees={minRupees} now={now}>{after}{unread}</NextPayment>;
  const short = main.shortfallPaise > 0;
  const rent = formatRupeesShort(main.paise);
  const have = t("cr.next.have", { have: formatRupeesShort(rentHavePaise(next)), rent });
  const vars = { rent, date: day(main.dueOn), add: formatRupeesShort(rentToAddPaise(main.shortfallPaise, minRupees)) };
  const line = short ? (oneDay ? (main.overdue ? "cr.pay.day.past" : "cr.pay.day") : "cr.pay.week") : oneDay ? (main.overdue ? "cr.next.ok.past" : "cr.next.ok") : "cr.pay.week.ok";
  return (
    <Card aria-labelledby="cr-next" headingId="cr-next" title={t("cr.pay.title")} data-part="next-payment" data-covered={short ? "no" : "yes"}>
      <p className="m-0 mb-2 text-[15px] font-semibold text-ink">{have}</p>
      <ProgressBar labelledBy="cr-next" value={rentHavePaise(next) / 100} max={main.paise / 100} text={have} tone={short ? "fill-brand-edge" : "fill-ink"} />
      {short ? <p role="status" data-part="rent-due" className="m-0 mt-2 text-[15px] font-semibold text-ink">{t(line, vars)}</p> : <p data-part="rent-covered" className="m-0 mt-2 text-[15px] text-muted">{t(line, vars)}</p>}
      <ul data-part="payment-rows" className="m-0 mt-2 flex list-none flex-col gap-1 p-0">
        {due.items.filter((i) => i.dueOn >= main.dueOn && i.dueOn <= main.lastDueOn).map((i, n) => (
          <li key={n} className="flex flex-wrap items-baseline justify-between gap-x-3 text-[15px] text-ink">
            <span>{t(i.kind === "number" ? "cr.pay.number" : "cr.pay.line")} · {i.overdue ? t("cr.pay.was", { date: day(i.dueOn) }) : day(i.dueOn)}</span>
            <span className="font-semibold tabular-nums">{formatRupeesShort(i.paise)}</span>
          </li>
        ))}
      </ul>
      {after}
      {unread}
    </Card>
  );
}
