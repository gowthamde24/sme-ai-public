import { describe, expect, it } from "vitest";

import { parseRupees } from "@/lib/lists/types";
import { rupeesToPaise } from "@/lib/money";
import { parseAmount } from "@/lib/staff/invoices";
import { parseRupees as parseGoodwill } from "@/lib/staff/reasons";

/** Review of 29 Dec 2026: "4500,50" became 4,50,050 and "4,5" became 45: a comma only counts where a grouping puts one (Indian or Western), everywhere money is typed. */
describe("typed money: a comma is only a grouping comma", () => {
  it("reads Indian and Western grouping and plain numbers", () => {
    for (const [text, paise] of [["4500", 450000], ["4,500", 450000], ["45,000", 4500000], ["1,00,000", 10000000], ["12,34,567", 123456700], ["1,234,567", 123456700], ["₹ 1,250.50", 125050], ["900", 90000]] as const) expect(rupeesToPaise(text), text).toBe(paise);
  });
  it("refuses a comma that is not in a grouping place", () => {
    for (const text of ["4500,50", "4,5", "45,00", "1,2345", ",500", "500,", "1,,000", "4.5,0", "12,3456.00", "1,00,0000"]) expect(rupeesToPaise(text), text).toBeNull();
  });
  it("the list price reader says the same", () => {
    expect(parseRupees("4500,50")).toBeNull();
    expect(parseRupees("4,5")).toBeNull();
    expect(parseRupees("1,450")).toBe(145000);
  });
  it("the staff readers say the same (invoice amounts, goodwill)", () => {
    expect(parseAmount("1,180")).toBe(118000);
    expect(parseAmount("1,18")).toBeNull();
    expect(parseAmount("4500,50")).toBeNull();
    expect(parseGoodwill("1,000")).toBe(100000);
    expect(parseGoodwill("1,00")).toBeNull();
    expect(parseGoodwill("10,00")).toBeNull();
  });
});
