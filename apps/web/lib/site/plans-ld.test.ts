import { describe, expect, it } from "vitest";

import { PLAN_FACTS } from "./plans";
import { plansLd } from "./plans-ld";

describe("the pricing page's structured data", () => {
  const ld = plansLd("https://stack19.com/pricing") as { offers: { name: string; price: number; availability: string; priceCurrency: string }[] };
  it("lists one plan, Pay per use, at the phone number's monthly price (owner, 11 Dec 2026): no Pro, no Business, no 'no monthly fee'", () => {
    expect(ld.offers.map((o) => [o.name, o.price, o.priceCurrency])).toEqual([["Pay per use", PLAN_FACTS.extraNumber, "INR"]]);
    expect(JSON.stringify(ld)).not.toMatch(/Business"|"Pro"|1999|5999|[Nn]o monthly fee/);
  });
  it("never says in stock (paid plans are not open) and names no date", () => {
    for (const o of ld.offers) expect(o.availability).toBe("https://schema.org/PreOrder");
    expect(JSON.stringify(ld)).not.toMatch(/20\d\d/);
  });
});
