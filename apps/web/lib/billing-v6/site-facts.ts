import type { PricePlan, Pricing } from "./pricing";
import { planKeyOf } from "@/lib/plan/names";
import { CANONICAL_ORIGIN } from "@/lib/site/business";
import { PLAN_FACTS, PUBLIC_PLANS, rupees } from "@/lib/site/plans";

/**
 * The website's facts the Billing page's "Your plan" needs (owner, 11 Dec 2026: the app matches the site), made on the SERVER and handed to the client card as plain data, so the card carries neither the site's plan
 * table nor its address list in its bundle (the Billing route's JavaScript has a ceiling): the business number's monthly fee, the public "Talk to us" form, and the paid plans the price list may no longer offer
 * (PAY_PER_USE_ONLY, #1399) with their short names and prices, for a business still on one.
 */
export function withSiteFacts(p: Pricing): Pricing {
  const ids: Record<string, string> = { pro: "sales_assistant", business: "sales_lead_finder" };
  const retired: PricePlan[] = PUBLIC_PLANS.filter((x) => x.monthly > 0 && ids[x.id]).map((x) => ({ id: ids[x.id], name: x.name, monthlyText: rupees(x.monthly), includedMinutes: x.minutes, rateText: null, numbersIncluded: 1, leadFinder: true }));
  // a plan is "retired" only if the list does not have it
  const offered = new Set(p.plans.map((x) => x.id));
  return { ...p, site: { numberFee: PLAN_FACTS.extraNumber.toLocaleString("en-IN"), talkHref: `${CANONICAL_ORIGIN}/talk-to-us`, retired: retired.filter((x) => !offered.has(x.id) && planKeyOf(x.id) !== null), free: p.plans.filter((x) => planKeyOf(x.id) === "payg").map((x) => x.id) } };
}
