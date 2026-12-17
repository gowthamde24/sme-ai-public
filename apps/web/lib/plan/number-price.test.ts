import { describe, expect, it } from "vitest";

import { EXTRA_NUMBER_PAISE } from "@/lib/plan/plans-v2";
import { PLAN_FACTS, rupees } from "@/lib/site/plans";

// ONE monthly rent for a number on every screen (owner, 17 Dec 2026): the picker rows and the first number ("₹499 a month, from your credits"), the calling-account step and the "holds {price}" note of Verify
// your business (EXTRA_NUMBER_PAISE), and the public pricing page (PLAN_FACTS). Two constants exist for history; this pins them together so the price can never differ between two places.
describe("the price of a number", () => {
  it("is the same in rupees and in paise", () => {
    expect(EXTRA_NUMBER_PAISE).toBe(PLAN_FACTS.extraNumber * 100);
  });
  it("is shown as ₹499 today", () => {
    expect(rupees(PLAN_FACTS.extraNumber)).toBe("₹499");
  });
});
