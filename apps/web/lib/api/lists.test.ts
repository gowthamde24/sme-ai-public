import { describe, expect, it } from "vitest";

import { parseRupees, rupees } from "@/lib/lists/types";

import { ApiRequestError } from "./client";
import { parseImportPreview, parseList, parseLists, parseRows, refusalOf } from "./lists";

const LIST = { id: "11111111-1111-4111-8111-111111111111", name: "Dress materials", kind: "products", is_main: false, row_count: 24, columns: [
  { key: "name", label: "Name", type: "text", choices: [], role: null, billing_period: null, quote_default: false },
  { key: "retail", label: "Retail price", type: "rupees", choices: [], role: "price", billing_period: "one_time", quote_default: true },
  { key: "stock", label: "Availability", type: "choice", choices: ["In stock", "Out"], role: "availability" },
] };

describe("lists: C1's answers, checked", () => {
  it("reads a list with its columns, roles and billing periods", () => {
    const l = parseList(LIST);
    expect(l).toMatchObject({ name: "Dress materials", kind: "products", rowCount: 24, isMain: false });
    expect(l.columns[1]).toMatchObject({ key: "retail", type: "rupees", role: "price", billingPeriod: "one_time", quoteDefault: true });
    expect(l.columns[2]).toMatchObject({ role: "availability", choices: ["In stock", "Out"], billingPeriod: null, quoteDefault: false });
    expect(parseLists({ lists: [LIST] })).toHaveLength(1);
  });
  it("reads a 'from ₹ up to ₹' range: a 'from' and an 'up_to' price column (C1 #1688; the web must read up_to before the API sends it)", () => {
    const range = { ...LIST, columns: [...LIST.columns.filter((c) => c.role !== "price"), { key: "lo", label: "From (₹)", type: "rupees", choices: [], role: "price", billing_period: "from", quote_default: false }, { key: "hi", label: "Up to (₹)", type: "rupees", choices: [], role: "price", billing_period: "up_to", quote_default: false }] };
    const l = parseList(range);
    expect(l.columns.filter((c) => c.role === "price").map((c) => c.billingPeriod)).toEqual(["from", "up_to"]);
  });
  it("a kind, a type or a role outside the contract is refused (nothing is guessed)", () => {
    expect(() => parseList({ ...LIST, kind: "cars" })).toThrow();
    expect(() => parseList({ ...LIST, columns: [{ ...LIST.columns[0], type: "money" }] })).toThrow();
    expect(() => parseList({ ...LIST, columns: [{ ...LIST.columns[1], role: "discount" }] })).toThrow();
  });
  it("reads rows: cells keyed by column, a number or text or nothing, active unless said otherwise", () => {
    const page = parseRows({ items: [{ id: "r1", name: "Blue", cells: { retail: 145000, lining: "Cotton", note: null, bad: { x: 1 } } }], next_cursor: null });
    expect(page.items[0]).toMatchObject({ name: "Blue", active: true, cells: { retail: 145000, lining: "Cotton", note: null, bad: null } });
    expect(page.nextCursor).toBeNull();
  });
  it("a refusal is a closed word and the fields it names; anything else is 'unavailable'", () => {
    expect(refusalOf(new ApiRequestError(409, "list_limit", "x"))).toEqual({ ok: false, error: "list_limit" });
    expect(refusalOf(new ApiRequestError(409, "conflict", "x", "one_default_price", undefined, undefined, { fields: ["retail"] } as never))).toEqual({ ok: false, error: "one_default_price", fields: ["retail"] });
    expect(refusalOf(new ApiRequestError(403, "weird", "x"))).toEqual({ ok: false, error: "forbidden" });
    expect(refusalOf(new Error("boom"))).toEqual({ ok: false, error: "unavailable" });
  });
});

describe("rupees in whole paise", () => {
  it("draws ₹1,450 and ₹12,34,567.50", () => {
    expect(rupees(145000)).toBe("₹1,450");
    expect(rupees(123456750)).toBe("₹12,34,567.50");
  });
  it("reads what a person types; under ₹1 or not a number is nothing", () => {
    expect(parseRupees("1,450")).toBe(145000);
    expect(parseRupees("₹1,450.5")).toBe(145050);
    expect(parseRupees("0.50")).toBeNull();
    expect(parseRupees("abc")).toBeNull();
  });
});

describe("round two of the lists (26 Nov 2026)", () => {
  const col = { key: "category", label: "Category", type: "choice", choices: ["Silk", "Cotton"], role: "category", billing_period: null, quote_default: false };
  it("reads the Category role and a built-in list's `builtin` and `edit_in`; an unknown word for either is null, never a failure", () => {
    const l = parseList({ id: "11111111-1111-4111-8111-111111111111", name: "Sarees", kind: "products", is_main: false, row_count: 40, columns: [{ key: "name", label: "Name", type: "text" }, col], builtin: "catalogue", edit_in: "catalogue" });
    expect(l.columns[1]).toMatchObject({ role: "category", type: "choice", choices: ["Silk", "Cotton"] });
    expect([l.builtin, l.editIn]).toEqual(["catalogue", "catalogue"]);
    const m = parseList({ id: "22222222-2222-4222-8222-222222222222", name: "Mine", kind: "other", is_main: false, row_count: 0, columns: [{ key: "name", label: "Name", type: "text" }], builtin: "unheard_of", edit_in: 5 });
    expect([m.builtin, m.editIn]).toEqual([null, null]);
  });
  it("the import preview keeps rows with their cells, drops cells of odd types, and says when it could not read", () => {
    const p = parseImportPreview({ mapping: { Name: "name" }, rows: [{ name: "Cotton blue", cells: { retail: 145000, category: "Cotton", odd: { x: 1 } } }], notes: [{ code: "cell_unreadable", row: 3, column: "retail" }, { nonsense: true }], unclear: false });
    expect(p.rows).toEqual([{ name: "Cotton blue", cells: { retail: 145000, category: "Cotton", odd: null } }]);
    expect(p.notes).toEqual([{ code: "cell_unreadable", row: 3, column: "retail" }]);
    expect(parseImportPreview({ rows: [], notes: [], unclear: true }).unclear).toBe(true);
    expect(() => parseImportPreview({ rows: "x" })).toThrow();
  });
});


describe("lists: may the assistant tell a column (assistant_tell, 25 Dec 2026)", () => {
  const withTell = (t: unknown) => ({ ...LIST, columns: [LIST.columns[0], { ...LIST.columns[1], assistant_tell: t }] });
  it("reads it leniently: absent = none, an unknown reason = 'other', people and never are locked; never blocks the page", () => {
    expect(parseList(LIST).columns[1].tell).toBeUndefined();
    expect(parseList(withTell({ choice: null, tells: true, reason: null, locked: false })).columns[1].tell).toEqual({ choice: null, tells: true, reason: null, locked: false });
    expect(parseList(withTell({ choice: false, tells: false, reason: "something_new", locked: false })).columns[1].tell).toMatchObject({ reason: "other", locked: false });
    expect(parseList(withTell({ tells: false, reason: "people" })).columns[1].tell).toMatchObject({ locked: true });
    expect(parseList(withTell("yes")).columns[1].tell).toBeUndefined();
  });
});
