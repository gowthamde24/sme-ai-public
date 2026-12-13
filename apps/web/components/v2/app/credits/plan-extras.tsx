import type { BillingBalance } from "@/lib/billing-v6/balance";
import type { Pricing } from "@/lib/billing-v6/pricing";
import { planKeyOf } from "@/lib/plan/names";
import { CANONICAL_ORIGIN } from "@/lib/site/business";
import { sitePath } from "@/lib/site/paths";

import { btnQuiet } from "../ui";

/**
 * The static parts of "Your plan", drawn on the SERVER and handed to the client card (the Billing route's JavaScript has a ceiling): the website's second choice when only pay per use is sold (High volume,
 * Custom, Talk to us: owner, 11 Dec 2026) and the website's GST note under the cards.
 */
export function planExtras(pricing: Pricing, t: (key: string) => string, balance: BillingBalance | null = null, lang: string = "en"): { extraCard: React.ReactNode; foot: React.ReactNode; note: React.ReactNode } {
  const site = pricing.site;
  // a running plan the price list no longer offers (Pro or Business under PAY_PER_USE_ONLY, #1399): it stays as it is
  const sub = balance?.subscription && balance.subscription.status !== "cancelled" ? balance.subscription : null;
  const kept = sub && balance?.planId && !pricing.plans.some((p) => p.id === balance.planId) && site?.retired.some((p) => p.id === balance.planId);
  const freeOnly = pricing.plans.length > 0 && pricing.plans.every((p) => planKeyOf(p.id) === "payg");
  // the public "Talk to us" form in the owner's language (/te/talk-to-us, ...; English has no prefix)
  const talkHref = `${CANONICAL_ORIGIN}${sitePath(lang === "te" || lang === "hi" || lang === "kn" || lang === "ta" ? lang : "en", { kind: "page", page: "talk-to-us" })}`;
  return {
    extraCard:
      site && freeOnly ? (
        <li data-plan="high-volume" className="flex flex-col gap-1 rounded-xl border border-line p-4">
          <h3 className="m-0 text-lg font-bold text-ink">{t("cr.plan.hv")}</h3>
          <p className="m-0 font-display text-2xl font-extrabold text-ink">{t("cr.plan.hv.custom")}</p>
          <p className="m-0 mt-1 text-[15px] text-ink">{t("cr.plan.hv.for")}</p>
          <a href={talkHref} target="_blank" rel="noopener noreferrer" className={`mt-3 ${btnQuiet}`} data-part="plan-talk">
            {t("cr.plan.hv.talk")}
          </a>
        </li>
      ) : null,
    foot: <p className="m-0 mt-3 text-sm text-muted" data-part="plan-gst">{pricing.gstText ?? t("cr.plan.gst")}</p>,
    note: kept ? <p className="m-0 mt-2 text-sm text-muted" data-part="plan-kept">{t("cr.plan.kept")}</p> : null,
  };
}

/** The price list as the card shows it: a plan the list no longer offers gets its monthly price in words ("₹1,999 a month"), here on the server. */
export function withMonthWords(pricing: Pricing, t: (key: string, vars?: Record<string, string | number>) => string): Pricing {
  const site = pricing.site;
  return site ? { ...pricing, site: { ...site, retired: site.retired.map((p) => ({ ...p, monthlyText: t("cr.plan.month", { price: p.monthlyText }) })) } } : pricing;
}
