"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { CreditsFail, Order, StartFail } from "@/lib/api/credits";
import type { BillingBalance } from "@/lib/billing-v6/balance";
import type { PricePlan, Pricing } from "@/lib/billing-v6/pricing";
import { openPayment } from "@/lib/credits/pay";
import { unconfirmed } from "@/lib/credits/unconfirmed";
import { planKeyOf } from "@/lib/plan/names";
import { CANONICAL_ORIGIN } from "@/lib/site/business";
import { PLAN_FACTS, PUBLIC_PLANS, rupees } from "@/lib/site/plans";

import { NoRefundLine } from "../NoRefundLine";
import { Card } from "../Card";
import { alertBox, btnMain, btnQuiet, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type PlanActions = {
  order: (
    planId: string,
    planName: string,
  ) => Promise<{ ok: true; order: Order } | CreditsFail>;
  confirm: (
    orderId: string,
    paymentId: string,
    signature: string,
  ) => Promise<{ ok: true } | StartFail>;
  cancel: () => Promise<{ ok: true } | CreditsFail>;
  /** The first plan, when there is none (or the last one was cancelled): make the checkout, then start the plan with what was paid. */
  first: (
    planId: string,
    planName: string,
  ) => Promise<{ ok: true; order: Order } | CreditsFail>;
  start: (
    planId: string,
    orderId: string,
    provider: "cashfree" | "fake",
  ) => Promise<{ ok: true } | StartFail>;
};

/**
 * "Your plan" on the Billing page (pricing v2, docs/contracts/pricing-v2.md): the plan the business is on, the three plans with their prices and "Choose plan", which makes a plan order and opens the provider's checkout (Cashfree's hosted checkout or Razorpay; the same code as Add credits),
 * then confirms it. A running plan can be cancelled at the end of its period. Every price is C1's own text from `GET /v1/pricing`; the plans are looped, never named.
 */
/** "13 Dec 2026" in the page's language, India time (as the rest of this page writes dates); the stored text was shown as it came ("2026-12-13T15:35:31.415+00:00"). */
const dayOf = (iso: string | null | undefined, lang: string): string => {
  const at = iso ? new Date(iso) : null;
  return at && !Number.isNaN(at.getTime())
    ? new Intl.DateTimeFormat(`${lang}-IN`, {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        year: "numeric",
      }).format(at)
    : "";
};

/** The error words for a failed plan order (the 422 of a plan that is no longer sold has its own). */
const failKey = (e: string): string =>
  e === "forbidden"
    ? "cr.err.forbidden"
    : e === "billing_state"
      ? "cr.err.billing_state"
      : e === "plan_not_offered"
        ? "cr.err.plan_not_offered"
        : "cr.err.unavailable";

/** A plan the business is on that the price list no longer offers (PAY_PER_USE_ONLY, #1399: Pro and Business keep running for those on them): its short name and price from the site's own plan table. */
function keptPlan(id: string | null): PricePlan | null {
  const key = planKeyOf(id);
  const p = key ? PUBLIC_PLANS.find((x) => x.id === key) : undefined;
  if (!id || !p || p.monthly === 0) return null;
  return {
    id,
    name: p.name,
    monthlyText: rupees(p.monthly),
    includedMinutes: p.minutes,
    rateText: null,
    numbersIncluded: 1,
    leadFinder: true,
  };
}

export function PlanCard({
  pricing,
  balance,
  owner,
  words,
  actions,
  detailsHref,
  lang = "en",
}: {
  /** the page's language, for the date (a string: this is a client component) */ lang?: string;
  pricing: Pricing;
  balance: BillingBalance | null;
  owner: boolean;
  words: Words;
  actions: PlanActions;
  /** Billing details, offered when the API asks for the state first */ detailsHref?: string;
}) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, setBusy] = React.useState<string | null>(null);
  const [line, setLine] = React.useState<{
    text: string;
    tone: "ok" | "bad" | "info";
    details?: boolean;
  } | null>(null);
  // A plan is a subscription that is not cancelled (C1: `plan_id` says "payg" without one, so it is not used then). A balance that could not be read says nothing either way.
  const sub =
    balance?.subscription && balance.subscription.status !== "cancelled"
      ? balance.subscription
      : null;
  const noPlan = balance !== null && sub === null;
  const current = noPlan ? null : (balance?.planId ?? null);
  /** A first-plan checkout that is not confirmed yet: "Check the payment" asks the server again (safe to repeat; nothing is paid twice). */
  const [waiting, setWaiting] = React.useState<{
    planId: string;
    planName: string;
    orderId: string;
    provider: "cashfree" | "fake";
    /** what the payment window said when it did not say "paid" */ closed:
      "closed" | "failed" | null;
    hold: boolean;
  } | null>(null);
  /** The same for a CHANGE of a running plan. While either one may have taken money (`hold`), no other plan can be bought. */
  const [changing, setChanging] = React.useState<{
    planName: string;
    orderId: string;
    paymentId: string;
    signature: string;
    paid: boolean;
    hold: boolean;
  } | null>(null);
  // what a balance-only workspace pays per minute, in the API's own words (null when it does not say)
  const payRate = pricing.plans.find((p) => p.rateText)?.rateText ?? null;
  // only plans without a monthly fee are offered (PAY_PER_USE_ONLY on, #1399): no picker; the website's two choices are shown instead, Pay per use and High volume (talk to us)
  const freeOnly = pricing.plans.every((p) => planKeyOf(p.id) === "payg");
  const kept =
    current && !pricing.plans.some((p) => p.id === current)
      ? keptPlan(current)
      : null;
  const shown = kept ? [...pricing.plans, kept] : pricing.plans;
  const currentName = noPlan
    ? null
    : (shown.find((p) => p.id === current)?.name ?? balance?.planName ?? null);
  const begin = async (w: Omit<NonNullable<typeof waiting>, "hold">) => {
    const { closed } = w;
    const out = await actions
      .start(w.planId, w.orderId, w.provider)
      .catch(() => ({ ok: false as const, error: "unavailable" as const }));
    setBusy(null);
    if (out.ok) {
      setWaiting(null);
      setLine({ text: t("cr.plan.done", { plan: w.planName }), tone: "ok" });
      return router.refresh();
    }
    // the money may have gone unless the server says it sees no payment AND the window did not say "paid"
    const hold = !(out.error === "not_verified" && closed !== null);
    if (out.error === "not_verified") {
      setWaiting({ ...w, hold });
      // the payment page was closed or failed and the provider has no payment: say that; otherwise it may only be late
      return setLine({
        text: t(closed !== null ? "cr.pay.nopay" : "cr.plan.notyet"),
        tone: "bad",
      });
    }
    setWaiting({ ...w, hold });
    setLine({
      text: t(
        out.error === "mfa"
          ? "cr.plan.mfa"
          : out.error === "forbidden"
            ? "cr.err.forbidden"
            : "cr.pay.unknown",
      ),
      tone: "bad",
    });
  };
  const settle = async (w: Omit<NonNullable<typeof changing>, "hold">) => {
    const out = await actions
      .confirm(w.orderId, w.paymentId, w.signature)
      .catch(() => ({ ok: false as const, error: "unavailable" as const }));
    setBusy(null);
    if (out.ok) {
      setChanging(null);
      setLine({ text: t("cr.plan.done", { plan: w.planName }), tone: "ok" });
      return router.refresh();
    }
    const u = unconfirmed(out.error, w.paid);
    setChanging({ ...w, hold: u.hold });
    setLine({ text: t(u.line), tone: "bad" });
  };
  const buyFirst = async (planId: string, planName: string) => {
    const made = await actions.first(planId, planName);
    if (!made.ok) {
      setBusy(null);
      return setLine({
        text: t(failKey(made.error)),
        tone: "bad",
        details: made.error === "billing_state",
      });
    }
    const provider = made.order.provider === "cashfree" ? "cashfree" : "fake";
    const paid =
      provider === "cashfree"
        ? await openPayment(made.order)
        : ({ ok: true } as const);
    // asked either way: Cashfree's popup can close with an error text although the payment went through, and the server asks Cashfree
    await begin({
      planId,
      planName,
      orderId: made.order.orderId,
      provider,
      closed: paid.ok ? null : paid.reason,
    });
  };
  const choose = async (planId: string, planName: string) => {
    setBusy(planId);
    setLine(null);
    setWaiting(null);
    setChanging(null);
    if (noPlan) return buyFirst(planId, planName);
    const made = await actions.order(planId, planName);
    if (!made.ok) {
      setBusy(null);
      return setLine({
        text: t(failKey(made.error)),
        tone: "bad",
        details: made.error === "billing_state",
      });
    }
    const paid = await openPayment(made.order);
    if (!paid.ok) {
      const shut = () =>
        setLine({
          text: t(paid.reason === "closed" ? "cr.err.closed" : "cr.err.failed"),
          tone: paid.reason === "closed" ? "info" : "bad",
        });
      if (made.order.provider !== "cashfree") {
        setBusy(null);
        return shut();
      }
      // as for a top-up: Cashfree's popup can close with an error although the payment went through, so the server asks Cashfree
      return settle({
        planName,
        orderId: made.order.orderId,
        paymentId: `cf_${made.order.orderId}`,
        signature: "cashfree_no_signature",
        paid: false,
      });
    }
    await settle({
      planName,
      orderId: made.order.orderId,
      paymentId: paid.paymentId,
      signature: paid.signature,
      paid: true,
    });
  };
  const cancel = async () => {
    setBusy("cancel");
    const r = await actions.cancel();
    setBusy(null);
    if (!r.ok) return setLine({ text: t("cr.err.unavailable"), tone: "bad" });
    setLine({ text: t("cr.plan.cancelled"), tone: "ok" });
    router.refresh();
  };
  return (
    <Card
      data-part="plan"
      aria-labelledby="cr-plan"
      headingId="cr-plan"
      title={t("cr.plan.title")}
    >
      <p
        id="cr-plan-current"
        className="m-0 text-[15px] text-ink"
        data-part="plan-current"
      >
        {currentName
          ? t("cr.plan.current", { plan: currentName })
          : noPlan
            ? t(
                freeOnly
                  ? payRate
                    ? "cr.plan.payg.only"
                    : "cr.plan.payg.only.norate"
                  : payRate
                    ? "cr.plan.payg"
                    : "cr.plan.payg.norate",
                { rate: payRate ?? "" },
              )
            : t("cr.plan.none")}
        {sub
          ? ` · ${sub.cancelAtPeriodEnd ? t("cr.plan.ends", { date: dayOf(sub.periodEnd, lang) }) : t("cr.plan.renews", { date: dayOf(sub.periodEnd, lang) })}`
          : ""}
      </p>
      {noPlan ? (
        <p
          className="m-0 mt-3 flex flex-wrap items-center gap-2 text-[15px] font-semibold text-ink"
          data-part="plan-balance-only"
        >
          {t("cr.plan.balanceonly")}
          <span
            data-part="plan-here"
            className="rounded border border-ink px-1.5 py-0.5 text-xs font-bold"
          >
            {t("cr.plan.here")}
          </span>
        </p>
      ) : null}
      {kept ? (
        <p className="m-0 mt-2 text-sm text-muted" data-part="plan-kept">
          {t("cr.plan.kept")}
        </p>
      ) : null}
      <ul
        className={`m-0 mt-3 grid list-none gap-3 p-0 ${shown.length + (freeOnly ? 1 : 0) >= 3 ? "md:grid-cols-3" : "md:grid-cols-2"}`}
      >
        {shown.map((p) => {
          // a business on no plan is on Pay per use: that card is theirs (no "Choose plan" that would charge nothing)
          const mine =
            p.id === current || (noPlan && planKeyOf(p.id) === "payg");
          return (
            <li
              key={p.id}
              data-plan={p.id}
              className={`flex flex-col gap-1 rounded-xl border p-4 ${mine ? "border-ink" : "border-line"}`}
            >
              <h3 className="m-0 flex flex-wrap items-center gap-2 text-lg font-bold text-ink">
                {p.name}
                {mine ? (
                  <span
                    data-part="plan-current-tag"
                    className="rounded border border-ink px-1.5 py-0.5 text-xs font-bold"
                  >
                    {t("cr.plan.tag")}
                  </span>
                ) : null}
              </h3>
              <p className="m-0 font-display text-2xl font-extrabold text-ink">
                {p === kept
                  ? t("cr.plan.month", { price: p.monthlyText })
                  : p.monthlyText}
              </p>
              <p className="m-0 mt-1 text-[15px] text-ink">
                {p.includedMinutes
                  ? t("cr.plan.minutes", { n: p.includedMinutes })
                  : (p.rateText ?? "")}
              </p>
              {planKeyOf(p.id) === "payg" ? (
                <p
                  className="m-0 text-sm text-muted"
                  data-part="plan-number-fee"
                >
                  {t("cr.plan.number", {
                    price: PLAN_FACTS.extraNumber.toLocaleString("en-IN"),
                  })}
                </p>
              ) : null}
              {p.includedMinutes && p.rateText ? (
                <p className="m-0 text-sm text-muted">{p.rateText}</p>
              ) : null}
              {owner ? (
                mine ? (
                  // Pay per use with no plan running has nothing to manage: the tag says it is theirs
                  !sub ? null : (
                    // the running plan's own controls are the renewal line at the top and "Cancel at the end of the period" below: Manage goes to them (no money moves here)
                    <a
                      href={
                        sub && !sub.cancelAtPeriodEnd
                          ? "#cr-plan-cancel"
                          : "#cr-plan-current"
                      }
                      className={`mt-3 ${btnQuiet}`}
                      data-part="manage-plan"
                    >
                      {t("cr.plan.manage")}
                    </a>
                  )
                ) : (
                  <button
                    type="button"
                    disabled={
                      busy !== null || Boolean(waiting?.hold || changing?.hold)
                    }
                    onClick={() => void choose(p.id, p.name)}
                    className={`mt-3 ${btnMain}`}
                    data-part="choose-plan"
                  >
                    {busy === p.id ? t("cr.plan.opening") : t("cr.plan.choose")}
                  </button>
                )
              ) : null}
            </li>
          );
        })}
        {freeOnly ? (
          // the website's second choice (owner, 11 Dec 2026): no price, a conversation
          <li
            data-plan="high-volume"
            className="flex flex-col gap-1 rounded-xl border border-line p-4"
          >
            <h3 className="m-0 text-lg font-bold text-ink">
              {t("cr.plan.hv")}
            </h3>
            <p className="m-0 font-display text-2xl font-extrabold text-ink">
              {t("cr.plan.hv.custom")}
            </p>
            <p className="m-0 mt-1 text-[15px] text-ink">
              {t("cr.plan.hv.for")}
            </p>
            <a
              href={`${CANONICAL_ORIGIN}/talk-to-us`}
              target="_blank"
              rel="noopener noreferrer"
              className={`mt-3 ${btnQuiet}`}
              data-part="plan-talk"
            >
              {t("cr.plan.hv.talk")}
            </a>
          </li>
        ) : null}
      </ul>
      <p className="m-0 mt-3 text-sm text-muted" data-part="plan-gst">
        {t("cr.plan.gst")}
      </p>
      {owner ? <NoRefundLine words={words} className="mt-3" /> : null}
      {owner && sub && !sub.cancelAtPeriodEnd ? (
        <p id="cr-plan-cancel" className="m-0 mt-3">
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => void cancel()}
            className={btnQuiet}
            data-part="cancel-plan"
          >
            {t("cr.plan.cancel")}
          </button>
        </p>
      ) : null}
      {waiting || changing ? (
        <p className="m-0 mt-3">
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => {
              setBusy("check");
              if (waiting) void begin(waiting);
              else if (changing) void settle(changing);
            }}
            className={btnQuiet}
            data-part="check-payment"
          >
            {t("cr.plan.check")}
          </button>
        </p>
      ) : null}
      {line ? (
        <p
          role={line.tone === "bad" ? "alert" : "status"}
          className={`${line.tone === "bad" ? alertBox : line.tone === "ok" ? okBox : "mt-3 text-sm text-muted"} m-0`}
        >
          {line.text}
          {line.details && detailsHref ? (
            <>
              {" "}
              <a
                href={detailsHref}
                data-part="billing-details-go"
                className="font-semibold underline underline-offset-4"
              >
                {t("cr.err.billing_state.go")}
              </a>
            </>
          ) : null}
        </p>
      ) : null}
    </Card>
  );
}
