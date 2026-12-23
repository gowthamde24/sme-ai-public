import Link from "next/link";

import type { UsageByEmployee, UsageDays } from "@/lib/api/usage-by-employee";
import { USAGE_DAYS } from "@/lib/api/usage-by-employee";

import { Card } from "../Card";
import { LinkTabs } from "../ds/LinkTabs";
import { makeT, type Words } from "../words";

const DASH = "-";
const num = (n: number): string => n.toLocaleString("en-IN");
const share = (s: number | null): string => (s === null ? DASH : s > 0 && s < 0.01 ? "<1%" : `${Math.round(s * 100)}%`);

/** The address of the Billing page for a number of days on the Overview tab (the default tab and the default 30 days are left out of the address). */
export const spendHref = (base: string, days: UsageDays): string => `${base}/billing${days === 30 ? "" : `?days=${days}`}`;

/**
 * "Spending by employee" on the Billing overview (IA step 2; C1's docs/contracts/insights.md section 3): what each AI employee spent over 7, 30 or 90 days (calls, billed minutes, spent, the average for a call, the share), one row for the Lead Finder searches, the total, and
 * the choice of days as real links. A value with nothing under it is "-". Nothing spent in the period is said in one plain line, with no table. Server markup. A workspace with the API not ready (`usage` null) says so in the card's place.
 */
export function SpendByEmployee({ usage, days, base, words }: { usage: UsageByEmployee | null; days: UsageDays; base: string; words: Words }) {
  const t = makeT(words);
  const role = (code: string): string => (words[`emp.role.${code}`] !== undefined ? t(`emp.role.${code}`) : t("emp.role.custom"));
  const picker = <LinkTabs label={t("cr.spend.days.label")} part="spend-days" className="!mt-0 mb-3" tabs={USAGE_DAYS.map((d) => ({ key: String(d), label: t(`cr.spend.days.${d}`), href: spendHref(base, d), current: d === days }))} />;
  if (usage === null)
    return (
      <Card aria-labelledby="cr-spend" headingId="cr-spend" title={t("cr.spend.title")} data-part="spend">
        {picker}
        <p role="status" className="m-0 text-[15px] text-muted">
          {t("cr.spend.na")}
        </p>
      </Card>
    );
  const nothing = usage.totalSpentPaise === 0 && usage.employees.every((e) => e.spentPaise === 0 && e.calls === 0) && usage.searches.spentPaise === 0;
  const th = "px-2 py-2 text-left text-sm font-semibold text-muted first:pl-0 last:pr-0";
  const td = "px-2 py-3 align-top text-[15px] text-ink first:pl-0 last:pr-0";
  const right = " text-right tabular-nums";
  // on a phone Role, Minutes and the average are left out, so that Spent and Share are on the screen without sliding (seen cut off at 360 px, 27 Nov)
  const wide = " hidden sm:table-cell";
  return (
    <Card aria-labelledby="cr-spend" headingId="cr-spend" title={t("cr.spend.title")} data-part="spend">
      {picker}
      {nothing ? (
        <p data-part="spend-none" className="m-0 text-[15px] text-muted">
          {t("cr.spend.none", { n: usage.days })}
        </p>
      ) : (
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
                  </th>
                  <td className={`${td} text-muted${wide}`}>{role(e.role)}</td>
                  <td className={td + right}>{num(e.calls)}</td>
                  <td className={td + right + wide}>{e.calls === 0 ? DASH : (Math.round(e.minutes * 10) / 10).toLocaleString("en-IN")}</td>
                  <td className={`${td}${right} font-semibold`}>{e.spentText}</td>
                  <td className={td + right + wide}>{e.avgPerCallText ?? DASH}</td>
                  <td className={td + right}>{share(e.share)}</td>
                </tr>
              ))}
              <tr data-row="searches" className="border-b border-line">
                <th scope="row" className={`${td} text-left font-semibold`}>{t("cr.spend.searches")}</th>
                <td className={`${td} text-muted${wide}`}>{DASH}</td>
                <td className={td + right}>{num(usage.searches.searches)}</td>
                <td className={td + right + wide}>{DASH}</td>
                <td className={`${td}${right} font-semibold`}>{usage.searches.spentText}</td>
                <td className={td + right + wide}>{DASH}</td>
                <td className={td + right}>{share(usage.searches.share)}</td>
              </tr>
              {/* C1's #1709 (app audit item 10): the phone number's rent, so the rows add up to the total; the API's own label and amount */}
              {usage.rent ? (
                <tr data-row="rent" className="border-b border-line">
                  <th scope="row" className={`${td} text-left font-semibold`}>{usage.rent.label}</th>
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
                <th scope="row" className={`${td} text-left font-bold`}>{t("cr.spend.total")}</th>
                <td className={td + wide} />
                <td className={td} />
                <td className={td + wide} />
                <td className={`${td}${right} font-bold`}>{usage.totalSpentText}</td>
                <td className={td + wide} />
                <td className={td} />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
      <p className="m-0 mt-3 text-sm text-muted">
        {t("cr.spend.note")}{" "}
        <Link href={`${base}/employees`} prefetch={false} className="font-semibold text-brand-text underline underline-offset-4">
          {t("cr.spend.team")}
        </Link>
      </p>
    </Card>
  );
}
