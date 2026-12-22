import { planName } from "@/lib/plan/names";

/**
 * The plans and their prices (C1's `GET /v1/pricing`, any signed-in user; docs/contracts/pricing-v2.md): `{gst_text, free_start_text, plans: [{id, name, monthly_text, included_minutes (the API may still send yearly fields: the web ignores them, monthly only, owner 20 Nov), rate_text, numbers_included, lead_finder, lines}]}`.
 * The ids are data (payg, sales_assistant, sales_lead_finder): the screen loops over `plans`, it never names one. The texts are C1's own words; the screen shows them as they are, except the plan NAME, which goes through lib/plan/names.ts (Pay as you go / Pro / Business). Pure.
 */
export type PricePlan = { id: string; name: string; monthlyText: string; includedMinutes: number | null; rateText: string | null; numbersIncluded: number | null; leadFinder: boolean };
export type Pricing = { gstText: string | null; freeStartText: string | null; plans: PricePlan[]; /** The website's facts, added on the server (lib/billing-v6/site-facts.ts). */ site?: { numberFee: string; retired: PricePlan[]; /** the ids of the plans without a monthly fee (Pay per use) */ free: string[]; /** only plans without a fee are offered (PAY_PER_USE_ONLY) */ freeOnly: boolean } };

/**
 * Whether a plan with a monthly fee can be bought now: the price list (with the site's facts, lib/billing-v6/site-facts.ts) offers one. False while only pay per use is sold (the API's PAY_PER_USE_ONLY, #1399: `site.freeOnly`)
 * and when the price list could not be read: then no screen promises a paid plan (customer walkthrough 16 Dec 2026). Pure.
 */
export const plansSold = (p: Pricing | null | undefined): boolean => p?.site?.freeOnly === false;

const text = (v: unknown, max = 120): string | null => (typeof v === "string" && v.trim().length > 0 && v.length <= max ? v : null);
const whole = (v: unknown): number | null => (typeof v === "number" && Number.isSafeInteger(v) && v >= 0 && v <= 10_000_000 ? v : null);

export function parsePricing(json: unknown): Pricing | null {
  if (typeof json !== "object" || json === null || Array.isArray(json)) return null;
  const o = json as Record<string, unknown>;
  if (!Array.isArray(o.plans) || o.plans.length === 0 || o.plans.length > 10) return null;
  const plans: PricePlan[] = [];
  for (const p of o.plans) {
    if (typeof p !== "object" || p === null || Array.isArray(p)) return null;
    const x = p as Record<string, unknown>;
    const id = text(x.id, 60);
    const apiName = text(x.name, 60);
    const monthly = text(x.monthly_text, 60);
    if (id === null || apiName === null || monthly === null) return null;
    const name = planName(id, apiName) ?? apiName;
    plans.push({ id, name, monthlyText: monthly, includedMinutes: whole(x.included_minutes), rateText: text(x.rate_text, 60), numbersIncluded: whole(x.numbers_included), leadFinder: x.lead_finder === true });
  }
  return { gstText: text(o.gst_text), freeStartText: text(o.free_start_text), plans };
}

/** The test catalogue = the owner's FINAL pricing of 19 Nov (decision-plans-and-pricing.md, same numbers as lib/site/plans.ts; a test pins them together): every plan has every feature, 1 number included, extra minutes ₹5. (Was the 13 Nov pricing: ₹4.50 / ₹4 a minute, 3 numbers.): pay as you go, Pro, Business (the ids are C1's: payg, sales_assistant, sales_lead_finder). */
export const MOCK_PRICING: Pricing = {
  gstText: "+18% GST on invoices",
  freeStartText: "₹30 free to start, no card", // the launch offer (e-mail-only); no screen shows this text any more (the catalogue's holds the phone-checked amount)
  plans: [
    { id: "payg", name: "Pay per use", monthlyText: "No monthly fee", includedMinutes: 0, rateText: "₹5 a minute", numbersIncluded: 1, leadFinder: true },
    { id: "sales_assistant", name: "Pro", monthlyText: "₹1,999 a month", includedMinutes: 500, rateText: "₹5 a minute", numbersIncluded: 1, leadFinder: true },
    { id: "sales_lead_finder", name: "Business", monthlyText: "₹5,999 a month", includedMinutes: 1500, rateText: "₹5 a minute", numbersIncluded: 1, leadFinder: true },
  ],
};
