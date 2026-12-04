import Link from "next/link";

import type { Statement, StatementRange as Range } from "@/lib/api/credits";

import { btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/**
 * The statement's period (owner, 2 Dec 2026; C1 credits-topup.md `from` and `to`, India time, both days included): a plain form that reloads the tab with `?from=&to=` (dates only: nothing private sits in the address), no script.
 * With a period the statement also says the balance at its start and at its end. `bad` = dates that were typed but cannot be used (not real days, or `from` after `to`): said, and the whole statement is shown instead.
 */
export function StatementRange({ words, range, bad, statement, tabHref }: { words: Words; range: Range | null; bad: boolean; statement: Statement | null; tabHref: string }) {
  const t = makeT(words);
  return (
    <div data-part="statement-range" className="mb-4">
      <form method="get" className="flex flex-wrap items-end gap-3">
        <input type="hidden" name="tab" value="statement" />
        <div>
          <label htmlFor="st-from" className={fieldLabel}>
            {t("cr.range.from")}
          </label>
          <input id="st-from" name="from" type="date" required defaultValue={range?.from ?? ""} className={`${fieldInput} !w-auto`} />
        </div>
        <div>
          <label htmlFor="st-to" className={fieldLabel}>
            {t("cr.range.to")}
          </label>
          <input id="st-to" name="to" type="date" required defaultValue={range?.to ?? ""} className={`${fieldInput} !w-auto`} />
        </div>
        <button type="submit" className={btnQuiet}>
          {t("cr.range.show")}
        </button>
        {range ? (
          <Link href={tabHref} className="inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-2">
            {t("cr.range.clear")}
          </Link>
        ) : null}
      </form>
      {bad ? (
        <p role="alert" data-part="range-bad" className="m-0 mt-2 text-[15px] font-semibold text-ink">
          {t("cr.range.bad")}
        </p>
      ) : null}
      {range && statement && statement.openingText && statement.closingText ? (
        <p data-part="range-balances" className="m-0 mt-3 text-[15px] text-muted">
          {t("cr.range.balances", { from: range.from, to: range.to, opening: statement.openingText, closing: statement.closingText })}
        </p>
      ) : null}
    </div>
  );
}
