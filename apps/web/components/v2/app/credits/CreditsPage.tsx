import type { Pricing } from "@/lib/billing-v6/pricing";
import { PlanCard, type PlanActions } from "./PlanCard";
import { planExtras, withMonthWords } from "./plan-extras";
import Link from "next/link";

import type { Statement as StatementData, StatementRange as RangeData, Topup, TopupOptions } from "@/lib/api/credits";
import type { BusinessProfile } from "@/lib/api/gstin";
import type { UsageByEmployee, UsageDays } from "@/lib/api/usage-by-employee";
import type { WorkspaceProfile } from "@/lib/api/workspace";
import type { BillingBalance } from "@/lib/billing-v6/balance";

import { formatRupeesShort } from "@/lib/money";
import { firstPayment } from "@/lib/billing/payments-due";
import { daysToRent } from "@/lib/billing/rent-due";

import { AddCredits } from "./AddCredits";
import { BillingDetails, type AddressEdit } from "./BillingDetails";
import { CallCosts } from "./CallCosts";
import { CheckPayments, type CheckResult } from "./CheckPayments";
import { LowBalance } from "./LowBalance";
import { NextPayment } from "./NextPayment";
import { NextPayments } from "./NextPayments";
import { SpendByEmployee } from "./SpendByEmployee";
import { Statement } from "./Statement";
import { StatementRange } from "./StatementRange";
import { LinkTabs } from "../ds/LinkTabs";
import { PageTop } from "../parts";
import { pageMain } from "../ui";
import { makeT, type Words } from "../words";
import { Card, cardBox } from "../Card";

export const BILLING_TABS = ["overview", "statement", "details"] as const;
export type BillingTab = (typeof BILLING_TABS)[number];
/** The address of one tab of the Billing page (Overview is the page itself). */
export const billingTabHref = (base: string, tab: BillingTab): string => `${base}/billing${tab === "overview" ? "" : `?tab=${tab}`}`;

type Actions = React.ComponentProps<typeof AddCredits>["actions"] & { statement: React.ComponentProps<typeof Statement>["load"] };

/**
 * Credits and billing (mock "Credits and billing"; C1's docs/contracts/credits-topup.md and insights.md; flag CREDITS_SCREENS) as three tabs that are real links (`?tab=`): OVERVIEW (the default: the balance with how long it lasts at this pace, Add credits (Owner), the low-balance and debt lines,
 * the next payment for the phone number as a bar, spent in 24 hours, calls in 30 days, the last top-up, what was used as one bar and by AI employee over 7, 30 or 90 days, and what calls cost), STATEMENT (the statement and the invoices, one for each paid top-up, opened as a printable page) and BILLING DETAILS (what is printed on the invoices, read only,
 * with the way to Settings). A part the API cannot give is said in its place and the rest still draws. Admin sees everything and cannot add.
 */
export function CreditsPage({ words, lang, base, tab = "overview", balance, debtPaise, options, topups, statement, owner, actions, help, usage: read = null, usageDays = 30, workspace = null, business = null, pricing = null, planBalance = null, planActions = null, address = null, range = null, rangeBad = false, checkPayments = null, checkResult = null, aiLimit = null, replies = null, numbers = null }: { /** "Your numbers" with Renew now and Stop renewing (NUMBER_RENEW_NOW), drawn by the page under the next payment */ numbers?: React.ReactNode; /** what automatic replies cost, drawn by the page around this page's own "Add credits" (null = this person cannot add, or payments are not open) */ replies?: ((add: React.ReactNode) => React.ReactNode) | null; /** the limit for help inside the app, drawn by the page (only from 80%) */ aiLimit?: React.ReactNode; /** The statement's period (two dates) and whether dates were typed that cannot be used */ range?: RangeData | null; rangeBad?: boolean; /** "Check my payments" (the Owner): the server action the form posts to, and what the tab was opened with after it */ checkPayments?: (() => Promise<void>) | null; checkResult?: CheckResult; /** Business billing details' form: Owner and Admin only */ address?: AddressEdit | null; /** The plans and their prices (GET /v1/pricing) and the moves of "Your plan": the plan card is there only when both are */ pricing?: Pricing | null; planBalance?: BillingBalance | null; planActions?: PlanActions | null; words: Words; lang: string; base: string; /** the open tab (`?tab=`) */ tab?: BillingTab; balance: BillingBalance | null; /** The wallet ran past zero (call billing): the debt in paise, which the next top-up pays first. */ debtPaise?: number | null; options: TopupOptions | null; topups: readonly Topup[] | null; statement: StatementData | null; owner: boolean; actions: Actions; help: React.ReactNode; /** Spending by employee and the overview numbers (`GET /billing/usage-by-employee`); null = the API has none yet or it could not be read */ usage?: UsageByEmployee | null; usageDays?: UsageDays; /** the Billing details tab */ workspace?: WorkspaceProfile | null; business?: BusinessProfile | null }) {
  const t = makeT(words);
  const minutes = balance?.minutesEstimate ?? null;
  // C1's #1709: only the API's own `exempt: true` says calls are free (app audit item 9); then no low-balance line and no rent warning. The rent line is the API's numbers (item 12).
  const exempt = balance?.exempt === true || planBalance?.exempt === true;
  // the usage API counts what was charged: for a free shop it knows nothing about its calls, so nothing from it is said, not even "none"; the same when it says "none" and nothing is known about the shop
  const known = balance !== null || planBalance !== null;
  const usage = exempt || (!known && read !== null && read.calls30d === 0 && read.totalSpentPaise === 0) ? null : read;
  const next = exempt ? null : (balance?.nextRent ?? planBalance?.nextRent ?? null);
  const due = exempt ? null : (balance?.payments ?? planBalance?.payments ?? null);
  const freeLeft = (planBalance ?? balance)?.freeStartLeftText ?? null;
  const last = topups?.find((x) => x.state === "paid") ?? null;
  // no payment provider ready (the API says checkout_ready: false; every payment start would answer 503, C1 14 Dec 2026): one calm sentence and no payment button, whatever the mode
  const payable = options !== null && options.checkoutReady;
  // a free shop (the API's `exempt: true`) is never asked to pay: no Add credits, no debt line and no plan card, even when a later read works (review of #1713)
  const add = !exempt && owner && options ? (payable ? <AddCredits options={options} words={words} actions={actions} detailsHref={billingTabHref(base, "details")} /> : <p data-part="payments-soon" className="m-0 text-[15px] text-muted">{words["cr.soon"] ?? ""}</p>) : null;
  const paid = last ? { text: last.addedText, at: last.paidAt ?? last.createdAt } : null;
  const lastTop = usage ? (usage.lastTopUp ? { text: usage.lastTopUp.amountText, at: usage.lastTopUp.at } : null) : paid;
  const day = (iso: string) => new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
  // the API's days count calls and searches only: when the phone number's payment falls inside them (or nothing is known about it) the days would promise too much, and the line is left out; the bar below says what is due
  const first = (due && firstPayment(due)) ?? next;
  const daysHold = usage !== null && (usage.runwayDays === null || (known && due?.complete !== false && (first === null || daysToRent(first) > usage.runwayDays)));
  const runway = usage && daysHold ? (usage.runwayDays === null ? t("cr.ov.runway.none") : usage.runwayDays === 1 ? t("cr.ov.runway.one") : t("cr.ov.runway", { n: usage.runwayDays.toLocaleString("en-IN") })) : null;
  const stat = (part: string, label: string, value: string, sub?: string) => (
    <div data-part={part} className={`${cardBox} flex flex-col gap-1`}>
      <p className="m-0 text-sm text-muted">{label}</p>
      <p className="m-0 font-display text-[26px] font-bold leading-none tracking-tight text-ink">{value}</p>
      {sub ? <p className="m-0 text-sm text-muted">{sub}</p> : null}
    </div>
  );
  const tabs = (
    <LinkTabs
      label={t("cr.tabs.label")}
      part="billing-tabs"
      className="!mt-4"
      tabs={BILLING_TABS.map((k) => ({ key: k, label: t(`cr.tab.${k}`), href: billingTabHref(base, k), current: k === tab }))}
    />
  );
  return (
    <main className={pageMain} lang={lang} data-screen="credits" data-tab={tab}>
      {help}
      <PageTop title={t("cr.title")} sub={t("cr.sub")} />
      {tabs}
      <div className="mt-4 flex flex-col gap-4">
        {tab === "overview" ? (
          <>
            {!exempt && debtPaise ? (
              <p role="status" data-part="debt" className={`${cardBox} m-0 flex items-start gap-2 text-[15px] font-semibold text-ink`}>
                <span aria-hidden="true" className="mt-2 size-2 shrink-0 rounded-full bg-brand" />
                <span className="min-w-0 flex-1">{t("cr.debt", { n: formatRupeesShort(debtPaise) })}</span>
                {add}
              </p>
            ) : null}
            {exempt ? (
              <p role="status" data-part="exempt" className={`${cardBox} m-0 text-[15px] font-semibold text-ink`}>
                {t("cr.exempt.title")}
              </p>
            ) : null}
            {!exempt && !debtPaise && balance?.low && minutes !== null ? <LowBalance minutes={minutes} words={words} add={add} /> : null}
            <Card data-part="balance" className="flex flex-col gap-3">
              <div className="flex flex-wrap items-end gap-x-9 gap-y-3">
                <div>
                  <p className="m-0 text-sm text-muted">{t("cr.balance")}</p>
                  <p className="m-0 font-display text-[40px] font-bold leading-none tracking-tight text-ink">{balance?.text ?? "—"}</p>
                  {minutes !== null ? <p className="m-0 mt-1 text-sm text-muted">{t("cr.minutes", { n: minutes })}</p> : null}
                  {runway ? (
                    <p data-part="runway" className="m-0 mt-1 text-sm text-muted">
                      {runway}
                    </p>
                  ) : null}
                </div>
                {!balance?.low && !debtPaise && add ? <div className="md:ml-auto">{add}</div> : null}
              </div>
              <p className="m-0 border-t border-line pt-3 text-[15px] text-muted">{t("cr.note")}</p>
            </Card>
            {due ? <NextPayments due={due} fallback={next} lang={lang} words={words} minRupees={options?.customMin ?? null} /> : next ? <NextPayment next={next} lang={lang} words={words} minRupees={options?.customMin ?? null} /> : null}
            {numbers}
            {exempt ? null : replies?.(payable ? add : null)}
            {aiLimit}
            {/* the free start, only while some of it is left (the API's own text, e.g. "₹30"; no amount is written here) */}
            {freeLeft ? (
              <p data-part="free-start-left" className="m-0 text-[15px] text-ink">
                {t("cr.free.left", { left: freeLeft })}
              </p>
            ) : null}

            <div data-part="overview-stats" className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {usage ? stat("spent-24h", t("cr.ov.spent24"), usage.spent24hText) : null}
              {usage ? stat("calls-30d", t("cr.ov.calls30"), usage.calls30d.toLocaleString("en-IN")) : null}
              {stat("last-topup", t("cr.last"), lastTop ? lastTop.text : t("cr.none"), lastTop ? day(lastTop.at) : undefined)}
            </div>
            {usage === null && !exempt ? (
              <p role="status" data-part="usage-na" className="m-0 text-sm text-muted">
                {t("cr.ov.na")}
              </p>
            ) : null}

            {!exempt && pricing && planActions && (options === null || payable) ? (
              <PlanCard
                lang={lang}
                pricing={withMonthWords(pricing, t)}
                balance={planBalance ?? balance}
                // while the balance cannot be read, which plan they are on is unknown: no plan buttons then (review, 12 Dec 2026)
                owner={owner && (planBalance ?? balance) !== null}
                words={words}
                actions={planActions}
                detailsHref={billingTabHref(base, "details")}
                // drawn here on the server (the card's own bundle stays small): High volume when only pay per use is sold, and the GST note
                {...planExtras(pricing, t, planBalance ?? balance, lang)}
              />
            ) : null}

            {exempt ? null : <SpendByEmployee usage={usage} days={usageDays} base={base} words={words} />}

            <CallCosts words={words} />
          </>
        ) : null}

        {tab === "statement" ? (
          <>
            <Card aria-labelledby="cr-st" headingId="cr-st" title={t("cr.statement")}>
              <StatementRange words={words} range={range} bad={rangeBad} statement={statement} tabHref={billingTabHref(base, "statement")} />
              {statement ? <Statement first={statement} words={words} base={base} load={actions.statement} /> : <p className="m-0 text-[15px] text-muted">{t("cr.err.unavailable")}</p>}
            </Card>

            {checkPayments ? (
              <Card aria-labelledby="cr-chk" headingId="cr-chk" title={t("cr.payments")}>
                <CheckPayments words={words} check={checkPayments} result={checkResult} />
              </Card>
            ) : null}

            <Card aria-labelledby="cr-inv" headingId="cr-inv" title={t("cr.invoices")}>
              {topups && topups.some((x) => x.invoiceNumber) ? (
                <ul className="m-0 flex list-none flex-col border-t border-line p-0" data-part="invoices">
                  {topups
                    .filter((x) => x.invoiceNumber)
                    .map((x) => (
                      <li key={x.orderId} className="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-line py-3">
                        <Link href={`${base}/billing/invoices/${x.invoiceNumber}`} className="text-[16px] font-semibold text-ink underline underline-offset-2">
                          {t("cr.invoice", { n: x.invoiceNumber ?? "" })}
                        </Link>
                        <span className="text-[15px] text-muted">
                          {x.totalText}
                          {x.refunded ? " · " + t("cr.kind.refund") : ""}
                        </span>
                      </li>
                    ))}
                </ul>
              ) : (
                <p className="m-0 text-[15px] text-muted">{t("cr.invoices.none")}</p>
              )}
              {topups && topups.some((x) => x.state !== "paid") ? (
                <ul className="m-0 mt-3 flex list-none flex-col p-0" data-part="topup-attempts">
                  {topups
                    .filter((x) => x.state !== "paid")
                    .slice(0, 3)
                    .map((x) => (
                      <li key={x.orderId} className="py-1 text-[14px] text-muted">
                        {x.addedText} · {t(`cr.state.${x.state}` as "cr.state.pending")}
                        {x.failureText ? ` · ${x.failureText}` : ""}
                      </li>
                    ))}
                </ul>
              ) : null}
            </Card>
          </>
        ) : null}

        {tab === "details" ? <BillingDetails workspace={workspace} business={business} base={base} words={words} address={address} /> : null}
      </div>
    </main>
  );
}
