import { notFound, redirect } from "next/navigation";

import { BillingV2 } from "@/components/v2/app/billing/v2/BillingV2";
import { BRAND_NAME } from "@/design/brand";
import { BILLING_TABS, CreditsPage, type BillingTab } from "@/components/v2/app/credits/CreditsPage";
import { BillingV6 } from "@/components/v2/app/billing/BillingV6";
import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { ApiDownV2, NotShownV2, PageTop } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { appT } from "@/i18n/app";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { readWallet } from "@/lib/api/wallet";
import { escalate } from "@/lib/api/failure";
import { requireUser } from "@/lib/auth/session";
import { readBillingBalance, readInvoices, readPricing } from "@/lib/billing-v6/source";
import { TOPUP_CHOICES } from "@/lib/billing-v6/mock-state";
import { formatRupeesShort } from "@/lib/money";
import { getBalance, getOptions, getStatement, listTopups, rangeOf } from "@/lib/api/credits";
import { ExemptBilling } from "@/components/v2/app/credits/ExemptBilling";
import { checkResultOf } from "@/components/v2/app/credits/CheckPayments";
import { getBusinessProfile } from "@/lib/api/gstin";
import { getUsageByEmployee, USAGE_DAYS, type UsageDays } from "@/lib/api/usage-by-employee";
import { getWorkspaceProfile } from "@/lib/api/workspace";
import { CallBillingFacts } from "@/components/v2/app/calls/panel/CallBillingFacts";
import { balanceScreens, billingV2, callsPanel, creditsScreens, designV6, earlyAccess, extraLines, numberRenewNow, usageScreens } from "@/lib/screens/flag";
import { AiLimit } from "@/components/v2/app/usage/AiLimit";
import { UsageView } from "@/components/v2/app/usage/UsageView";

import { readAiLimit, readUsed } from "../usage/read";

import { freeStartAction, setLimitAction, topupAction } from "./actions";
import { redeemPromoAction } from "./promo-actions";
import { PromoBox } from "@/components/v2/app/billing/PromoBox";
import { ReplyPriceCard } from "@/components/v2/app/billing/ReplyPriceLines";
import { readReplyPrice } from "@/lib/api/reply-price";
import { HowYouPay } from "@/components/v2/app/billing/HowYouPay";
import { PLAN_FACTS } from "@/lib/site/plans";
import { promoAnswerOf } from "@/lib/billing/promo";
import { saveBillingAddressAction } from "./billing-address-actions";
import { cancelPlanAction, confirmPlanAction, confirmTopupAction, createFirstPlanOrderAction, startPlanAction, createPlanOrderAction, createTopupAction, failTopupAction, loadStatementAction, loadStatementRangeAction, checkPaymentsAction } from "./credits-actions";
import { statementInWords } from "@/lib/credits/statement-words";
import { siteLaunched } from "@/lib/launch/launch";
import { readBalance } from "@/lib/balance/source";
import { readPlan } from "@/lib/phone-picker/renewal";
import { renewalAction, renewNowAction } from "../phone-number/picker-actions";

export const dynamic = "force-dynamic";
/** The browser tab says what the page is for (the customer walkthrough, 16 Dec 2026: it said only the brand; 23 Dec: "Billing", the menu's own word, true for a shop that never adds credits too). */
export const metadata = { title: `Billing · ${BRAND_NAME}` };

const pick = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

/**
 * /app/tenants/[tenantId]/billing (DESIGN_V6; Owner and Admin): the plan (name and price from `GET /v1/pricing`), the balance in rupees (`GET /billing/balance`) with the free start and Add money, and the invoices. Choosing or changing a plan is the plan picker's page
 * (/plans, with the Razorpay checkout). Top-up and invoices are TEST data until C1's Razorpay routes exist. A plain 404 where DESIGN_V6 is off.
 */
export default async function BillingPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/billing">) {
  const { tenantId } = await params;
  if (!designV6() || !isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  const lang = await getLang();
  const t = appT(lang);
  if (tenant.role !== "owner" && tenant.role !== "admin") return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={t("bv6.title")} message={t("int.admins_only")} />;
  // "Have a code?" (owner, 14 Dec 2026; promo codes give free credit; only the Owner may redeem): folded, under every way the page is drawn
  const q = await searchParams;
  const promo = tenant.role === "owner" ? <PromoBox words={wordsFor(lang, ["promo."])} action={redeemPromoAction.bind(null, tenantId)} answer={promoAnswerOf(q.promo)} credit={typeof q.credit === "string" ? q.credit.slice(0, 20) : ""} /> : null;
  // a shop the API itself calls billing-exempt (C1's #1709 `exempt: true`; app audit item 9): "Calls are free for you", before any early-access page (an exempt shop is never told "early access")
  const known = await readBalance(user.accessToken, tenantId).catch(() => null);
  // a shop whose calls are free: its real calls and minutes when the API counted them (`calls_from: "calls"`), else nothing about them (an older API counts charged calls only: review of #1726), and the limit for help in the app once it is near
  const freeUsage = async () => {
    const mode = usageScreens();
    return mode === "off" ? null : <div id="usage" className="scroll-mt-20"><UsageView words={wordsFor(lang, ["us."])} {...(await readUsed(user.accessToken, tenantId, mode === "mock", false))} lang={lang} /></div>;
  };
  if (known?.exemptSaid) return <ExemptBilling words={wordsFor(lang, ["cr.exempt."])} lang={lang}>{await freeUsage()}{promo}</ExemptBilling>;
  // free early access (EARLY_ACCESS=1): nothing to pay, no balance, no top-up, no plan to pick; a link that still points here says so
  // after the LAUNCH button there is no "early access": the same calm page says payments open soon (nothing to pay, no payment button either way)
  if (earlyAccess()) {
    const launched = await siteLaunched();
    return (<main className={pageMain} lang={lang}><PageTop title={t(launched ? "ea.soon.title" : "ea.title")} sub={t(launched ? "ea.soon.body" : "ea.body")} />{promo}</main>);
  }
  // a billing-exempt workspace (plan early_access, lib/balance/source.ts) never pays: the calm early-access page, no balance, no Add credits, no plan to pick
  if (known?.exempt) return (<main className={pageMain} lang={lang}><PageTop title={t("ea.title")} sub={t("ea.body")} />{await freeUsage()}{promo}</main>);
  const base = `/app/tenants/${tenantId}`;
  // "How paying works" promises paying only once payments are open (the API's checkout_ready; planner, 14 Dec 2026): any doubt is "not yet"
  const payableNow = async (): Promise<boolean> => {
    try {
      return (await getOptions(user.accessToken, tenantId)).checkoutReady === true;
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      return false;
    }
  };
  // what automatic WhatsApp replies cost (the API's own numbers; its switch off = null = nothing is said)
  const readReplies = () => readReplyPrice(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null));
  const howReplies = (r: Awaited<ReturnType<typeof readReplies>>) => (r ? { free: r.freeLimit > 0 ? r.freeLimit.toLocaleString("en-IN") : null, price: r.per100.toLocaleString("en-IN") } : null);
  // CALLS_PANEL: "How calls are billed" (rows tagged Draft until the owner confirms them)
  const facts = callsPanel() ? <CallBillingFacts words={wordsFor(lang, ["cpn.bill."])} /> : null;
  // CREDITS_SCREENS (29 Nov 2026): the balance, Add credits (Razorpay Checkout), the low-balance line, the statement and the GST invoices, on C1's credits routes (a part that cannot be read is left out, never filled in)
  if (creditsScreens()) {
    // three tabs that are real links (`?tab=`): Overview (default), Statement, Billing details; each reads only what it draws. The spending table reads `?days=`.
    const sp = await searchParams;
    const tabRaw = pick(sp.tab);
    const tab: BillingTab = (BILLING_TABS as readonly string[]).includes(tabRaw ?? "") ? (tabRaw as BillingTab) : "overview";
    const daysRaw = Number(pick(sp.days));
    const usageDays: UsageDays = (USAGE_DAYS as readonly number[]).includes(daysRaw) ? (daysRaw as UsageDays) : 30;
    const auth = (error: unknown) => (error instanceof ApiAuthError ? redirect("/login") : null); // (a read that fails says so in its place; only a rejected session leaves the page)
    // the statement's period (`?from=&to=`, two real dates, from not after to); typed but unusable dates are said and the whole statement is shown
    const range = rangeOf(pick(sp.from), pick(sp.to));
    const rangeBad = !range && (pick(sp.from) !== undefined || pick(sp.to) !== undefined);
    const owns = tenant.role === "owner";
    const overview = tab === "overview";
    const statementTab = tab === "statement";
    const [read, options, topups, statement, usage, workspace, business, pricing, planBalance, ai, replies, numbersPlan] = await Promise.all([
      overview ? getBalance(user.accessToken, tenantId).catch(auth) : null,
      overview ? getOptions(user.accessToken, tenantId).catch(auth) : null,
      overview || statementTab ? listTopups(user.accessToken, tenantId).catch(auth) : null,
      statementTab ? getStatement(user.accessToken, tenantId, null, range).then(statementInWords).catch(auth) : null,
      overview ? getUsageByEmployee(user.accessToken, tenantId, usageDays).catch(auth) : null,
      tab === "details" ? getWorkspaceProfile(user.accessToken, tenantId).catch(auth) : null,
      tab === "details" ? getBusinessProfile(user.accessToken, tenantId).catch(auth) : null,
      // "Your plan" (pricing v2): the plans and their prices, and the plan this workspace is on; a part that cannot be read leaves the plan card out
      overview ? readPricing(user.accessToken).catch(auth) : null,
      overview ? readBillingBalance(user.accessToken, tenantId).catch(auth) : null,
      overview && usageScreens() !== "off" ? readAiLimit(user.accessToken, tenantId) : null,
      readReplies(),
      // "Your numbers" with Renew now and Stop renewing (NUMBER_RENEW_NOW, the Owner): the renewal part of the numbers answer, read only when the screens are on
      overview && owns && numberRenewNow() !== "off" ? readPlan(user.accessToken, tenantId).catch(auth) : null,
    ]);
    // the renewal card is its own chunk, loaded only while NUMBER_RENEW_NOW is on (it is not in the first load of Billing when the flag is off)
    const NumberRenewals = numbersPlan ? (await import("@/components/v2/app/credits/NumberRenewals")).NumberRenewals : null;
    return (
      <>
      <CreditsPage
        words={wordsFor(lang, ["cr.", "emp.role.", "emp.status.archived", "pay."])}
        lang={lang}
        base={base}
        tab={tab}
        help={helpTipFor(lang, base, "billing", true)}
        balance={read?.balance ?? null}
        debtPaise={read?.debtPaise ?? null}
        options={options}
        topups={topups}
        statement={statement}
        owner={tenant.role === "owner"}
        address={tab === "details" && (tenant.role === "owner" || tenant.role === "admin") ? { save: saveBillingAddressAction.bind(null, tenantId), securityHref: `${base}/settings?section=security` } : null}
        usage={usage}
        usageDays={usageDays}
        workspace={workspace}
        business={business}
        pricing={pricing}
        planBalance={planBalance}
        numbers={numbersPlan && NumberRenewals ? <NumberRenewals words={wordsFor(lang, ["ren."])} locale={lang === "te" ? "te-IN" : lang === "hi" ? "hi-IN" : lang === "kn" ? "kn-IN" : "en-IN"} numbers={numbersPlan.numbers} renew={renewalAction.bind(null, tenantId)} renewNow={renewNowAction.bind(null, tenantId)} /> : null}
        replies={replies ? (add) => <ReplyPriceCard price={replies} words={wordsFor(lang, ["rp."], ["ar.title"])} lang={lang} add={add} /> : null}
        aiLimit={<AiLimit ai={ai} words={wordsFor(lang, ["us."])} lang={lang} />}
        planActions={{ order: createPlanOrderAction.bind(null, tenantId), confirm: confirmPlanAction.bind(null, tenantId), cancel: cancelPlanAction.bind(null, tenantId), first: createFirstPlanOrderAction.bind(null, tenantId), start: startPlanAction.bind(null, tenantId) }}
        actions={{ create: createTopupAction.bind(null, tenantId), confirm: confirmTopupAction.bind(null, tenantId), fail: failTopupAction.bind(null, tenantId), statement: range ? loadStatementRangeAction.bind(null, tenantId, range.from, range.to) : loadStatementAction.bind(null, tenantId) }}
        range={range}
        rangeBad={rangeBad}
        checkPayments={owns ? checkPaymentsAction.bind(null, tenantId) : null}
        checkResult={owns ? checkResultOf({ check: pick(sp.check), c: pick(sp.c), s: pick(sp.s), f: pick(sp.f) }) : null}
      />
      <div className={pageMain}><HowYouPay words={wordsFor(lang, ["payhow."])} numberFee={PLAN_FACTS.extraNumber.toLocaleString("en-IN")} lineFee={extraLines() === "off" ? null : PLAN_FACTS.extraLine.toLocaleString("en-IN")} payable={await payableNow()} replies={howReplies(replies)} />{promo}</div>
      </>
    );
  }
  // BILLING_V2 (owner's final pricing): ONE ₹ wallet with a usage line per feature, limits, warnings, the upgrade hint and numbers on demand; unset = the page below, unchanged
  if (billingV2() !== "off") {
    const demo = (await searchParams).demo;
    const replies = await readReplies();
    const wallet = await readWallet(user.accessToken, tenantId, typeof demo === "string" ? demo : null);
    return (
      <>
      <BillingV2
        words={wordsFor(lang, ["bill.", "bv6.", "pay."], ["rp.nonumber"])}
        lang={lang}
        base={base}
        help={helpTipFor(lang, base, "billing", true)}
        wallet={wallet}
        replies={howReplies(replies)}
        facts={facts}
        owner={tenant.role === "owner"}
        topupAmounts={TOPUP_CHOICES.map((paise) => ({ paise, text: formatRupeesShort(paise) }))}
        actions={{ freeStart: freeStartAction.bind(null, tenantId), topup: topupAction.bind(null, tenantId), setLimit: setLimitAction.bind(null, tenantId) }}
      />
      <div className={pageMain}><HowYouPay words={wordsFor(lang, ["payhow."])} numberFee={PLAN_FACTS.extraNumber.toLocaleString("en-IN")} lineFee={extraLines() === "off" ? null : PLAN_FACTS.extraLine.toLocaleString("en-IN")} payable={await payableNow()} replies={howReplies(replies)} />{promo}</div>
      </>
    );
  }
  const [balance, pricing, invoices] = await Promise.all([readBillingBalance(user.accessToken, tenantId), readPricing(user.accessToken), readInvoices()]);
  return (
    <>
    <BillingV6
      words={wordsFor(lang, ["bv6.", "pay."])}
      lang={lang}
      base={base}
      help={helpTipFor(lang, base, "billing", true)}
      balance={balance}
      pricing={pricing}
      invoices={invoices}
      owner={tenant.role === "owner"}
      topupAmounts={TOPUP_CHOICES.map((paise) => ({ paise, text: formatRupeesShort(paise) }))}
      actions={{ freeStart: freeStartAction.bind(null, tenantId), topup: topupAction.bind(null, tenantId) }}
      mock={balanceScreens() === "mock"}
      facts={facts}
    />
    <div className={pageMain}><HowYouPay words={wordsFor(lang, ["payhow."])} numberFee={PLAN_FACTS.extraNumber.toLocaleString("en-IN")} lineFee={extraLines() === "off" ? null : PLAN_FACTS.extraLine.toLocaleString("en-IN")} payable={await payableNow()} replies={howReplies(await readReplies())} />{promo}</div>
    </>
  );
}
