import type { RentDue as RentDueData } from "@/lib/billing/rent-due";
import { dueParts } from "@/lib/billing/rent-due";
import { formatRupeesShort } from "@/lib/money";

import { cardBox } from "../Card";
import { dayText } from "../date-words";
import { makeT, type Words } from "../words";

/**
 * "₹499 is due on 18 January. Add ₹411 before then to keep your number." (app audit 22 Dec, item 12): the API's rent, day and shortfall written down (lib/billing/rent-due.ts), nothing worked out here.
 * Server markup, the neutral notice (a dot and a sentence). On Billing and on Phone numbers; `action` is the way to add credits where the page has none of its own.
 */
export function RentDue({ rent, lang, words, action = null }: { rent: RentDueData; lang: string; words: Words; action?: React.ReactNode }) {
  const t = makeT(words);
  const { y, m, d } = dueParts(rent.dueOn);
  return (
    <div role="status" data-part="rent-due" className={`${cardBox} flex flex-wrap items-center gap-x-3 gap-y-2 text-[15px] font-semibold text-ink`}>
      <span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-brand" />
      <span className="min-w-0 flex-1">{t("cr.rent.due", { rent: formatRupeesShort(rent.duePaise), date: dayText(lang, y, m, d, { month: "long" }), add: formatRupeesShort(rent.shortfallPaise) })}</span>
      {action}
    </div>
  );
}
