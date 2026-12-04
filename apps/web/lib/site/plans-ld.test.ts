import { describe, expect, it } from "vitest";

import { PUBLIC_PLANS } from "./plans";
import { plansLd } from "./plans-ld";

describe("the pricing page's structured data", () => {
  const ld = plansLd("https://stack19.com/pricing") as { offers: { name: string; price: number; availability: string; priceCurrency: string }[] };
  it("lists the three plans with the numbers of plans.ts, in rupees", () => {
    expect(ld.offers.map((o) => [o.name, o.price, o.priceCurrency])).toEqual(PUBLIC_PLANS.map((p) => [p.name, p.monthly, "INR"]));
  });
  it("never says in stock (paid plans are not open) and names no date", () => {
    for (const o of ld.offers) expect(o.availability).toBe("https://schema.org/PreOrder");
    expect(JSON.stringify(ld)).not.toMatch(/20\d\d/);
  });
});
