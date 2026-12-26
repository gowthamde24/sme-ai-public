import { ChevronDown } from "lucide-react";

import { makeT, type Words } from "../../words";
import { cardBox } from "../../Card";

const RULES = [1, 2, 3, 4, 5, 6] as const;

/** The public page that says the same in full (the site's acceptable-use page). */
export const CALLING_RULES_HREF = "/acceptable-use";

/**
 * "Before you start calling" (owner, 27 Nov 2026; IA step 2): OUR six rules of calling in plain words, ONE component and ONE set of words (`calling.rules.`) for every screen that starts calling: the Phone numbers page, the campaign and offer start pages, the call plan,
 * the Calls page (Lead sources folds it). A Card with the heading inside; `open` = the six lines are showing, otherwise the card is folded and the summary reads "Read the six rules". The hours are the call gate's own (10:00 to 21:00), do-not-call is automatic, the
 * business is the caller. "Learn more" opens the public acceptable-use page. Server markup: a native <details>, no script.
 */
export function CallingRules({ words, open = true, own = null }: { words: Words; open?: boolean; /** the business's own calling hours in words, shown under rule 2 when they are narrower than the law's (lib/limits/night.ts ownCallHours); null = nothing added */ own?: string | null }) {
  const t = makeT(words);
  return (
    <section data-part="calling-rules" data-open={open ? "true" : "false"} className={cardBox}>
      <details open={open} className="group">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 py-1 [&::-webkit-details-marker]:hidden">
          <h2 className="m-0 min-w-0 font-display text-[17px] font-extrabold text-ink">{t("calling.rules.title")}</h2>
          {/* the label says what pressing does: "Read the six rules" when folded, "Hide the six rules" when open (a native <details>: Enter and Space work, a screen reader says expanded or collapsed) */}
          <span className="inline-flex shrink-0 items-center gap-1.5 text-sm font-semibold text-muted">
            <span data-part="rules-read" className="group-open:hidden">
              {t("calling.rules.read")}
            </span>
            <span data-part="rules-hide" className="hidden group-open:inline">
              {t("calling.rules.hide")}
            </span>
            <ChevronDown aria-hidden="true" className="size-4 transition-transform group-open:rotate-180" />
          </span>
        </summary>
        <ol role="list" className="m-0 mt-1 list-none p-0">
          {RULES.map((n) => (
            <li key={n} data-rule={n} className="grid grid-cols-[26px_minmax(0,1fr)] gap-3 border-t border-line py-2.5 text-[15px] text-ink">
              <span aria-hidden="true" className="grid size-[22px] place-items-center rounded-md border border-line text-[13px] font-bold text-muted">
                {n}
              </span>
              <span className="min-w-0 break-words">
                {t(`calling.rules.${n}`)}
                {n === 2 && own ? (
                  <span data-part="rules-own-hours" className="mt-0.5 block font-semibold">
                    {own}
                  </span>
                ) : null}
              </span>
            </li>
          ))}
        </ol>
        <p className="m-0 border-t border-line pt-2">
          <a data-part="rules-more" href={CALLING_RULES_HREF} className="inline-flex min-h-11 items-center justify-center border border-edge bg-surface px-3.5 text-[13px] font-semibold text-ink hover:bg-surface-2">
            {t("calling.rules.more")}
          </a>
        </p>
      </details>
    </section>
  );
}
