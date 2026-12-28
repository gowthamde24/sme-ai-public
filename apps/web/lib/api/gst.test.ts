import { describe, expect, it } from "vitest";

import { gstShop, parseGst, rateToBps } from "./prices";

const U = "00000000-0000-4000-8000-000000000001";

describe("the GST rate", () => {
  it("takes at most one decimal: 12.5 and 18 are fine, 12.25 is not", () => {
    expect(rateToBps("18")).toBe(1800);
    expect(rateToBps("12.5")).toBe(1250);
    expect(rateToBps("12,5")).toBe(1250);
    expect(rateToBps("5 %")).toBe(500);
    expect(rateToBps("12.25")).toBeNull();
    expect(rateToBps("101")).toBeNull();
    expect(rateToBps("abc")).toBeNull();
    expect(rateToBps("")).toBeNull();
    expect(rateToBps("0")).toBe(0);
  });
});
describe("the GST answer", () => {
  it("reads the preview and the saved counts", () => {
    const r = parseGst({ ok: true, preview: true, replace_answered: false, catalogue: 23, entries: 2, lists: 1, list_prices: 19, already_answered: 4 });
    expect(r).toMatchObject({ preview: true, catalogue: 23, entries: 2, lists: 1, listPrices: 19, alreadyAnswered: 4, changed: null });
    expect(parseGst({ ok: true, preview: false, catalogue: 1, changed: { catalogue: 1, entries: 0, lists: 0 } }).changed).toEqual({ catalogue: 1, entries: 0, lists: 0 });
    expect(() => parseGst({ ok: false })).toThrow();
  });
  it("refuses a body the API would refuse: no answer, GST extra without a rate, a rate with two decimals", async () => {
    await expect(gstShop("t", U, { preview: true, gst_included: null, gst_bps: null, replace_answered: false })).rejects.toThrow();
    await expect(gstShop("t", U, { preview: true, gst_included: false, gst_bps: null, replace_answered: false })).rejects.toThrow();
    await expect(gstShop("t", U, { preview: true, gst_included: false, gst_bps: 1225, replace_answered: false })).rejects.toThrow();
  });
});
