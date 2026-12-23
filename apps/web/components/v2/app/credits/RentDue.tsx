import type { RentDue as RentDueData } from "@/lib/billing/rent-due";
import { dueParts, rentOverdue, rentToAddPaise } from "@/lib/billing/rent-due";
import { formatRupeesShort } from "@/lib/money";

import { cardBox } from "../Card";
import { dayText } from "../date-words";
import { makeT, type Words } from "../words";

/**
 * "₹499 is due on 18 January. Add ₹411 before then for your phone number." (app audit 22 Dec, item 12), or, once the day has passed (the API's `rent_overdue`; without it, the India date), "₹499 was due on 18 January. Add ₹411 to pay it." (review of #1713):
 * the API's rent and day written down; the amount to add is the API's shortfall rounded up to whole rupees and never below the smallest top-up (`minRupees`, lib/billing/rent-due.ts).
 * Server markup, the neutral notice (a dot and a sentence). On Billing and on Phone numbers; `action` is the way to add credits where the page has none of its own.
 */
export function RentDue({ rent, lang, words, action = null, minRupees = null, now }: { rent: RentDueData; lang: string; words: Words; action?: React.ReactNode; /** the smallest top-up the Add credits box accepts (GET /credits/topup-options); null = not known */ minRupees?: number | null; now?: Date }) {
  return (
    <div role="status" data-part="rent-due" className={`${cardBox} flex flex-wrap items-center gap-x-3 gap-y-2 text-[15px] font-semibold text-ink`}>
      <span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-brand" />
      <span className="min-w-0 flex-1">{rentSentence(rent, lang, words, minRupees, now)}</span>
      {action}
    </div>
  );
}

/** The sentence itself: the API's amount and day, and what to add. Billing draws it under its bar (NextPayment), Phone numbers in the notice above. */
export function rentSentence(rent: RentDueData, lang: string, words: Words, minRupees: number | null = null, now?: Date): string {
  const { y, m, d } = dueParts(rent.dueOn);
  return makeT(words)(rentOverdue(rent, now) ? "cr.rent.past" : "cr.rent.due", { rent: formatRupeesShort(rent.duePaise), date: dayText(lang, y, m, d, { month: "long" }), add: formatRupeesShort(rentToAddPaise(rent.shortfallPaise, minRupees)) });
}
