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

/** The other readers of typed money in the app (review, 29 Dec 2026): the same rule, so "4500,50" is never 4,50,050 anywhere. */
import { rupeesTyped } from "@/components/v2/app/setup/guided-logic";
import { rupeesToPaise as catalogueRupees } from "@/components/v2/app/catalogue/catalogue-logic";
import { parseRupees as orderRupees } from "@/lib/api/orders";
import { rupeesToPaise as importCost } from "@/lib/lead-desk/imports/types";
import { parseBigMoney } from "@/lib/sell/big-money";
import { rupeesOf } from "@/lib/sell/forms";
import { rupeesToPaise as topupRupees } from "@/lib/topups/input";

describe("every other reader of typed money says the same about commas", () => {
  const readers: [string, (t: string) => number | null | undefined][] = [
    ["catalogue price", catalogueRupees],
    ["what you sell price", rupeesOf],
    ["top-up", topupRupees],
    ["guided setup", (t) => rupeesTyped(t)],
    ["big money", parseBigMoney],
    ["order amount", orderRupees],
    ["lead import cost", importCost],
  ];
  for (const [name, read] of readers) {
    it(`${name}: grouping commas are read, stray commas are refused`, () => {
      expect(read("1,500"), "1,500").not.toBeNull();
      expect(read("1,500"), "1,500").not.toBeUndefined();
      for (const bad of ["4500,50", "4,5", "15,00", "1,,000", ",500"]) expect(read(bad) ?? null, bad).toBeNull();
    });
  }
  it("the values are right where the reader keeps paise or rupees", () => {
    expect(catalogueRupees("38,500")).toBe(3850000);
    expect(parseBigMoney("68,50,000")).toBe(6850000 * 100);
    expect(rupeesTyped("8,500")).toBe(8500);
  });
});

describe("'Rs 1,000', 'Rs.1000' and '1,000/-' are read as the price they say, everywhere money is typed (planner, 29 Dec 2026)", () => {
  const same: [string, (t: string) => number | null | undefined][] = [
    ["rupeesToPaise", rupeesToPaise],
    ["list prices", parseRupees],
    ["catalogue", catalogueRupees],
    ["what you sell", rupeesOf],
    ["top-up", topupRupees],
    ["guided", (t) => rupeesTyped(t)],
    ["big money", parseBigMoney],
    ["orders", orderRupees],
    ["import cost", importCost],
    ["staff invoices", parseAmount],
    ["goodwill", parseGoodwill],
  ];
  for (const [name, read] of same) {
    it(name, () => {
      const plain = read("1,000");
      expect(plain).not.toBeNull();
      for (const typed of ["Rs 1,000", "Rs.1000", "rs. 1,000", "1,000/-", "₹1,000/-", "Rs. 1,000/-", "1000/-"]) expect(read(typed), typed).toBe(plain);
      expect(read("Rs 4500,50") ?? null).toBeNull(); // the comma rule still holds
    });
  }
});

describe("rupeesToPaise keeps its bound without a separate safe-integer check", () => {
  it("a very long run of digits is refused, never read as a huge price", () => {
    expect(rupeesToPaise("9".repeat(40))).toBeNull();
    expect(rupeesToPaise("1" + ",000".repeat(15))).toBeNull();
    expect(rupeesToPaise("9".repeat(400))).toBeNull();
    expect(rupeesToPaise("999999999999")).toBeNull(); // ₹999,999,999,999 is over the default bound
  });
});

describe("the paise of every typed amount are exact (the decimals are rounded, never lost)", () => {
  it("every amount from 0.01 to 999.99 and a spread of larger ones", () => {
    for (let p = 1; p <= 99999; p += 7) expect(rupeesToPaise(`${Math.floor(p / 100)}.${String(p % 100).padStart(2, "0")}`), String(p)).toBe(p);
    for (const [t, p] of [["0.29", 29], ["4500.50", 450050], ["999999999999.99", 99999999999999], ["1,00,000.07", 10000007], ["12", 1200], ["12.5", 1250], ["7.", null]] as const) expect(rupeesToPaise(t, 1e15), t).toBe(p);
  });
});

/** Review of batch 3, 29 Dec 2026: "500 1000" was read as 50,01,000: a space between digits counts only in a grouping place, like a comma. */
describe("a space inside a number is a grouping place or an error", () => {
  const spaced: [string, (t: string) => number | null | undefined][] = [
    ["rupeesToPaise", rupeesToPaise],
    ["list prices", parseRupees],
    ["catalogue", catalogueRupees],
    ["what you sell", rupeesOf],
    ["top-up", topupRupees],
    ["guided", (t) => rupeesTyped(t)],
    ["staff invoices", parseAmount],
    ["goodwill", parseGoodwill],
  ];
  for (const [name, read] of spaced) {
    it(name, () => {
      const plain = read("1,000");
      expect(plain).not.toBeNull();
      for (const typed of ["1 000", "Rs 1 000", "1 000/-"]) expect(read(typed), typed).toBe(plain);
      for (const bad of ["500 1000", "1 0", "10 00", "4 5", "1 2345"]) expect(read(bad) ?? null, bad).toBeNull();
    });
  }
  it("the Indian grouping with spaces is read too", () => {
    expect(rupeesToPaise("1 00 000")).toBe(10000000);
    expect(rupeesToPaise("12 34 567.50")).toBe(123456750);
  });
});

describe("the lead import cost: nothing typed is 'no cost'; 'Rs' or '/-' alone is a slip", () => {
  it("empty is undefined, a bare sign is refused, a real cost is read", () => {
    expect(importCost("")).toBeUndefined();
    expect(importCost("   ")).toBeUndefined();
    expect(importCost("Rs")).toBeNull();
    expect(importCost("Rs.")).toBeNull();
    expect(importCost("/-")).toBeNull();
    expect(importCost("₹")).toBeNull();
    expect(importCost("Rs 12/-")).toBe(1200);
  });
});


/** Planner, 29 Dec 2026: a person typing a RANGE ("500 600") must not get a wrong price; and a number never mixes a comma and a space. */
describe("a space is a grouping place only when it cannot be a range", () => {
  const all: [string, (t: string) => number | null | undefined][] = [
    ["rupeesToPaise", rupeesToPaise],
    ["list prices", parseRupees],
    ["catalogue", catalogueRupees],
    ["what you sell", rupeesOf],
    ["top-up", topupRupees],
    ["guided", (t) => rupeesTyped(t)],
    ["staff invoices", parseAmount],
    ["goodwill", parseGoodwill],
    ["lead import cost", importCost],
  ];
  for (const [name, read] of all) {
    it(name, () => {
      for (const bad of ["500 600", "100 200", "100 000", "1,000 500", "1 000,500", "500 600 700", "Rs 500 600"]) expect(read(bad) ?? null, bad).toBeNull();
      const plain = read("10,000");
      for (const good of ["10 000", "Rs 10 000", "10 000/-"]) expect(read(good), good).toBe(plain);
      expect(read("1 000")).toBe(read("1,000"));
    });
  }
  it("the readable forms keep their values", () => {
    expect(rupeesToPaise("1 00 000")).toBe(10000000);
    expect(rupeesToPaise("1 500 600")).toBe(150060000);
    expect(rupeesToPaise("12 34 567")).toBe(123456700);
    expect(rupeesToPaise("100,000")).toBe(10000000); // a comma is not a range: unchanged
    expect(rupeesToPaise("Rs 1 000")).toBe(100000);
  });
});
