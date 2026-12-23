import Link from "next/link";

import type { UsageByEmployee, UsageDays } from "@/lib/api/usage-by-employee";
import { USAGE_DAYS } from "@/lib/api/usage-by-employee";

import { Card } from "../Card";
import { LinkTabs } from "../ds/LinkTabs";
import { formatRupeesShort } from "@/lib/money";
import { SplitBar, type Part } from "./Bars";
import { makeT, type Words } from "../words";

const DASH = "-";
const num = (n: number): string => n.toLocaleString("en-IN");
const share = (s: number | null): string => (s === null ? DASH : s > 0 && s < 0.01 ? "<1%" : `${Math.round(s * 100)}%`);

/** The address of the Billing page for a number of days on the Overview tab (the default tab and the default 30 days are left out of the address). */
export const spendHref = (base: string, days: UsageDays): string => `${base}/billing${days === 30 ? "" : `?days=${days}`}#usage`;

/**
 * What was used (23 Dec 2026: the Usage page is this part of Billing; its old address leads to `#usage`): one bar split into calls, the phone number with other charges, and searches when there are any, in the API's rupees, then
 * "Spending by employee" on the Billing overview (IA step 2; C1's docs/contracts/insights.md section 3): what each AI employee spent over 7, 30 or 90 days (calls, billed minutes, spent, the average for a call, the share), one row for the Lead Finder searches (only when there were any), the total, and
 * the choice of days as real links. A value with nothing under it is "-". Nothing spent in the period is said in one plain line, with no table. Server markup. A workspace with the API not ready (`usage` null) says so in the card's place.
 */
export function SpendByEmployee({ usage, days, base, words }: { usage: UsageByEmployee | null; days: UsageDays; base: string; words: Words }) {
  const t = makeT(words);
  const role = (code: string): string => (words[`emp.role.${code}`] !== undefined ? t(`emp.role.${code}`) : t("emp.role.custom"));
  const picker = <LinkTabs label={t("cr.spend.days.label")} part="spend-days" className="!mt-0 mb-3" tabs={USAGE_DAYS.map((d) => ({ key: String(d), label: t(`cr.spend.days.${d}`), href: spendHref(base, d), current: d === days }))} />;
  if (usage === null)
    return (
      <div id="usage" className="scroll-mt-20">
      <Card aria-labelledby="cr-spend" headingId="cr-spend" title={t("cr.use.title")} data-part="spend">
        {picker}
        <p role="status" className="m-0 text-[15px] text-muted">
          {t("cr.spend.na")}
        </p>
      </Card>
      </div>
    );
  const nothing = usage.totalSpentPaise === 0 && usage.employees.every((e) => e.spentPaise === 0 && e.calls === 0) && usage.searches.spentPaise === 0;
  const searched = usage.searches.spentPaise > 0 || usage.searches.searches > 0;
  // the API's own sum: everything in the total that is neither a call nor a search is the phone number and other charges
  const callsPaise = usage.employees.reduce((a, e) => a + e.spentPaise, 0);
  const restPaise = Math.max(0, usage.totalSpentPaise - callsPaise - usage.searches.spentPaise);
  const parts: Part[] = [
    { key: "calls", label: t("cr.use.calls"), paise: callsPaise, text: formatRupeesShort(callsPaise) },
    { key: "number", label: t("cr.use.number"), paise: restPaise, text: formatRupeesShort(restPaise) },
    { key: "searches", label: t("cr.spend.searches"), paise: usage.searches.spentPaise, text: usage.searches.spentText },
  ];
  const minutesText = (n: number): string => (Math.round(n * 10) / 10).toLocaleString("en-IN");
  const allCalls = usage.employees.reduce((a, e) => a + e.calls, 0);
  const allMinutes = usage.employees.reduce((a, e) => a + e.minutes, 0);
  // on a phone the Minutes column is left out for room, so the minutes stand under the name
  const under = (n: number) => <span data-part="minutes-under" className="block text-sm font-normal text-muted sm:hidden">{Math.round(n * 10) / 10 === 1 ? t("cr.use.min.one") : t("cr.use.min", { n: minutesText(n) })}</span>;
  const th = "px-2 py-2 text-left text-sm font-semibold text-muted first:pl-0 last:pr-0";
  const td = "px-2 py-3 align-top text-[15px] text-ink first:pl-0 last:pr-0";
  const right = " text-right tabular-nums";
  // on a phone Role, Minutes and the average are left out, so that Spent and Share are on the screen without sliding (seen cut off at 360 px, 27 Nov)
  const wide = " hidden sm:table-cell";
  return (
    <div id="usage" className="scroll-mt-20">
    <Card aria-labelledby="cr-spend" headingId="cr-spend" title={t("cr.use.title")} data-part="spend">
      {picker}
      {nothing ? (
        <p data-part="spend-none" className="m-0 text-[15px] text-muted">
          {t("cr.spend.none", { n: usage.days })}
        </p>
      ) : (
        <>
        <p data-part="used-total" className="m-0 mb-2 text-[15px] font-semibold text-ink">{t("cr.use.total", { amount: usage.totalSpentText, n: usage.days })}</p>
        <SplitBar parts={parts} />
        <h3 className="m-0 mt-5 mb-1 text-[15px] font-bold text-ink">{t("cr.spend.title")}</h3>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse sm:min-w-[34rem]" data-part="spend-table">
            <caption className="sr-only">{t("cr.spend.caption", { n: usage.days })}</caption>
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className={th}>{t("cr.spend.col.name")}</th>
                <th scope="col" className={th + wide}>{t("cr.spend.col.role")}</th>
                <th scope="col" className={th + right}>{t("cr.spend.col.calls")}</th>
                <th scope="col" className={th + right + wide}>{t("cr.spend.col.minutes")}</th>
                <th scope="col" className={th + right}>{t("cr.spend.col.spent")}</th>
                <th scope="col" className={th + right + wide}>{t("cr.spend.col.avg")}</th>
                <th scope="col" className={th + right}>{t("cr.spend.col.share")}</th>
              </tr>
            </thead>
            <tbody>
              {usage.employees.map((e) => (
                <tr key={e.employeeId} data-row="employee" className="border-b border-line">
                  <th scope="row" className={`${td} text-left font-semibold`}>
                    {e.name}
                    {e.status === "archived" ? <span className="ml-1.5 text-sm font-normal text-muted">{t("emp.status.archived")}</span> : null}
                    {e.calls === 0 ? null : under(e.minutes)}
                  </th>
                  <td className={`${td} text-muted${wide}`}>{role(e.role)}</td>
                  <td className={td + right}>{num(e.calls)}</td>
                  <td className={td + right + wide}>{e.calls === 0 ? DASH : minutesText(e.minutes)}</td>
                  <td className={`${td}${right} font-semibold`}>{e.spentText}</td>
                  <td className={td + right + wide}>{e.avgPerCallText ?? DASH}</td>
                  <td className={td + right}>{share(e.share)}</td>
                </tr>
              ))}
              {searched ? <tr data-row="searches" className="border-b border-line">
                <th scope="row" className={`${td} text-left font-semibold`}>{t("cr.spend.searches")}</th>
                <td className={`${td} text-muted${wide}`}>{DASH}</td>
                <td className={td + right}>{num(usage.searches.searches)}</td>
                <td className={td + right + wide}>{DASH}</td>
                <td className={`${td}${right} font-semibold`}>{usage.searches.spentText}</td>
                <td className={td + right + wide}>{DASH}</td>
                <td className={td + right}>{share(usage.searches.share)}</td>
              </tr> : null}
              {/* C1's #1709 (app audit item 10): the phone number's rent, so the rows add up to the total; the API's amount, our own words for its label */}
              {usage.rent ? (
                <tr data-row="rent" className="border-b border-line">
                  <th scope="row" className={`${td} text-left font-semibold`}>{t("cr.use.number")}</th>
                  <td className={`${td} text-muted${wide}`}>{DASH}</td>
                  <td className={td + right}>{DASH}</td>
                  <td className={td + right + wide}>{DASH}</td>
                  <td className={`${td}${right} font-semibold`}>{usage.rent.spentText}</td>
                  <td className={td + right + wide}>{DASH}</td>
                  <td className={td + right}>{share(usage.rent.share)}</td>
                </tr>
              ) : null}
            </tbody>
            <tfoot>
              <tr data-row="total">
                <th scope="row" className={`${td} text-left font-bold`}>
                  {t("cr.spend.total")}
                  {allCalls === 0 ? null : under(allMinutes)}
                </th>
                <td className={td + wide} />
                <td className={`${td}${right} font-bold`}>{num(allCalls)}</td>
                <td className={`${td}${right}${wide} font-bold`}>{allCalls === 0 ? DASH : minutesText(allMinutes)}</td>
                <td className={`${td}${right} font-bold`}>{usage.totalSpentText}</td>
                <td className={td + wide} />
                <td className={td} />
              </tr>
            </tfoot>
          </table>
        </div>
        </>
      )}
      <p className="m-0 mt-3 text-sm text-muted">
        {t("cr.spend.note")}{" "}
        <Link href={`${base}/employees`} prefetch={false} className="font-semibold text-brand-text underline underline-offset-4">
          {t("cr.spend.team")}
        </Link>
      </p>
    </Card>
    </div>
  );
}
