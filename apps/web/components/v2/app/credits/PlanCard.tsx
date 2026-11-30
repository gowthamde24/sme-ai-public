"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { CreditsFail, Order } from "@/lib/api/credits";
import type { BillingBalance } from "@/lib/billing-v6/balance";
import type { Pricing } from "@/lib/billing-v6/pricing";
import { payOrder } from "@/lib/credits/checkout";

import { NoRefundLine } from "../NoRefundLine";
import { Card } from "../Card";
import { alertBox, btnMain, btnQuiet, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type PlanActions = {
  order: (planId: string, planName: string) => Promise<{ ok: true; order: Order } | CreditsFail>;
  confirm: (orderId: string, paymentId: string, signature: string) => Promise<{ ok: true } | CreditsFail>;
  cancel: () => Promise<{ ok: true } | CreditsFail>;
};

/**
 * "Your plan" on the Billing page (pricing v2, docs/contracts/pricing-v2.md): the plan the business is on, the three plans with their prices and "Choose plan", which makes a plan order and opens the provider's checkout (Cashfree's hosted checkout or Razorpay; the same code as Add credits),
 * then confirms it. A running plan can be cancelled at the end of its period. Every price is C1's own text from `GET /v1/pricing`; the plans are looped, never named.
 */
export function PlanCard({ pricing, balance, owner, words, actions, detailsHref }: { pricing: Pricing; balance: BillingBalance | null; owner: boolean; words: Words; actions: PlanActions; /** Billing details, offered when the API asks for the state first */ detailsHref?: string }) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, setBusy] = React.useState<string | null>(null);
  const [line, setLine] = React.useState<{ text: string; tone: "ok" | "bad" | "info"; details?: boolean } | null>(null);
  const current = balance?.planId ?? null;
  const sub = balance?.subscription ?? null;
  const currentName = pricing.plans.find((p) => p.id === current)?.name ?? balance?.planName ?? null;
  const choose = async (planId: string, planName: string) => {
    setBusy(planId);
    setLine(null);
    const made = await actions.order(planId, planName);
    if (!made.ok) {
      setBusy(null);
      return setLine({ text: t(made.error === "forbidden" ? "cr.err.forbidden" : made.error === "billing_state" ? "cr.err.billing_state" : "cr.err.unavailable"), tone: "bad", details: made.error === "billing_state" });
    }
    const paid = await payOrder(made.order);
    if (!paid.ok) {
      setBusy(null);
      return setLine({ text: t(paid.reason === "closed" ? "cr.err.closed" : "cr.err.failed"), tone: paid.reason === "closed" ? "info" : "bad" });
    }
    const done = await actions.confirm(made.order.orderId, paid.paymentId, paid.signature);
    setBusy(null);
    if (!done.ok) return setLine({ text: t("cr.plan.err.confirm"), tone: "bad" });
    setLine({ text: t("cr.plan.done", { plan: planName }), tone: "ok" });
    router.refresh();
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
    <Card data-part="plan" aria-labelledby="cr-plan" headingId="cr-plan" title={t("cr.plan.title")}>
      <p className="m-0 text-[15px] text-ink" data-part="plan-current">
        {currentName ? t("cr.plan.current", { plan: currentName }) : t("cr.plan.none")}
        {sub ? ` · ${sub.cancelAtPeriodEnd ? t("cr.plan.ends", { date: sub.periodEnd ?? "" }) : t("cr.plan.renews", { date: sub.periodEnd ?? "" })}` : ""}
      </p>
      <ul className="m-0 mt-3 grid list-none gap-3 p-0 md:grid-cols-3">
        {pricing.plans.map((p) => {
          const mine = p.id === current;
          return (
            <li key={p.id} data-plan={p.id} className={`flex flex-col gap-1 rounded-xl border p-4 ${mine ? "border-ink" : "border-line"}`}>
              <h3 className="m-0 text-lg font-bold text-ink">{p.name}</h3>
              <p className="m-0 font-display text-2xl font-extrabold text-ink">{p.monthlyText}</p>
              {pricing.gstText ? <p className="m-0 text-sm text-muted">{pricing.gstText}</p> : null}
              <p className="m-0 mt-1 text-[15px] text-ink">{p.includedMinutes ? t("cr.plan.minutes", { n: p.includedMinutes }) : p.rateText ?? ""}</p>
              {p.includedMinutes && p.rateText ? <p className="m-0 text-sm text-muted">{p.rateText}</p> : null}
              {owner ? (
                <button type="button" disabled={mine || busy !== null} onClick={() => void choose(p.id, p.name)} className={`mt-3 ${mine ? btnQuiet : btnMain}`} data-part="choose-plan">
                  {mine ? t("cr.plan.yours") : busy === p.id ? t("cr.plan.opening") : t("cr.plan.choose")}
                </button>
              ) : null}
            </li>
          );
        })}
      </ul>
      {owner ? <NoRefundLine words={words} className="mt-3" /> : null}
      {owner && sub && !sub.cancelAtPeriodEnd ? (
        <p className="m-0 mt-3">
          <button type="button" disabled={busy !== null} onClick={() => void cancel()} className={btnQuiet} data-part="cancel-plan">
            {t("cr.plan.cancel")}
          </button>
        </p>
      ) : null}
      {line ? (
        <p role={line.tone === "bad" ? "alert" : "status"} className={`${line.tone === "bad" ? alertBox : line.tone === "ok" ? okBox : "mt-3 text-sm text-muted"} m-0`}>
          {line.text}
          {line.details && detailsHref ? (
            <>
              {" "}
              <a href={detailsHref} data-part="billing-details-go" className="font-semibold underline underline-offset-4">
                {t("cr.err.billing_state.go")}
              </a>
            </>
          ) : null}
        </p>
      ) : null}
    </Card>
  );
}
