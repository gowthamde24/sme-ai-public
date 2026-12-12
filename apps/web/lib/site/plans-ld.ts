import { BRAND_NAME } from "@/design/brand";

import { PLAN_FACTS, SHOWN_PLANS } from "./plans";

/**
 * schema.org data for the pricing page (site audit 5 Dec 2026, A13): the application and the one plan the site shows, Pay per use, as an offer: its monthly price is the phone number, calls are by the minute. Honest by
 * construction: paid plans are not open yet (early access is free), so the offer says `PreOrder`, never `InStock`; amounts come from lib/site/plans.ts (the one place the numbers live), and no date is named.
 */
export function plansLd(url: string): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: BRAND_NAME,
    applicationCategory: "BusinessApplication",
    operatingSystem: "Web",
    url,
    offers: SHOWN_PLANS.map((p) => ({
      "@type": "Offer",
      name: p.name,
      price: PLAN_FACTS.extraNumber,
      priceCurrency: "INR",
      availability: "https://schema.org/PreOrder",
      priceSpecification: { "@type": "UnitPriceSpecification", price: PLAN_FACTS.extraNumber, priceCurrency: "INR", billingDuration: "P1M", valueAddedTaxIncluded: false, description: `₹${PLAN_FACTS.extraMinute} a minute plus ₹${PLAN_FACTS.extraNumber} a month for your business number. Excluding GST. Free during early access.` },
    })),
  };
}
