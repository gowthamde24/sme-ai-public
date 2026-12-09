import { BRAND_NAME } from "@/design/brand";

import { PUBLIC_PLANS, PLAN_FACTS, hasNoFee } from "./plans";

/**
 * schema.org data for the pricing page (site audit 5 Dec 2026, A13): the application and its three plans as offers. Honest by construction: paid plans are not open yet (early access is free),
 * so each offer says `PreOrder`, never `InStock`; amounts come from lib/site/plans.ts (the one place the numbers live), and no date is named.
 */
export function plansLd(url: string): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: BRAND_NAME,
    applicationCategory: "BusinessApplication",
    operatingSystem: "Web",
    url,
    offers: PUBLIC_PLANS.map((p) => ({
      "@type": "Offer",
      name: p.name,
      price: p.monthly,
      priceCurrency: "INR",
      availability: "https://schema.org/PreOrder",
      priceSpecification: hasNoFee(p)
        ? { "@type": "UnitPriceSpecification", price: 0, priceCurrency: "INR", valueAddedTaxIncluded: false, description: `No monthly fee. Calls are paid by the minute, plus ${PLAN_FACTS.gstPercent}% GST` }
        : { "@type": "UnitPriceSpecification", price: p.monthly, priceCurrency: "INR", billingDuration: "P1M", valueAddedTaxIncluded: false, description: `Plus ${PLAN_FACTS.gstPercent}% GST` },
    })),
  };
}
