import { describe, expect, it } from "vitest";

import { ApiRequestError } from "./client";
import { parsePrices, refusedRows, savePrices } from "./prices";

const U = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

describe("prices client", () => {
  it("reads the answer in closed words and says whether quotes follow", () => {
    const r = parsePrices({ request_id: U(9), replayed: true, quotes_updated: false, ok: true, items: [{ kind: "catalogue", id: U(1), result: "saved", price_paise: 450000 }, { kind: "catalogue", id: U(2), result: "weird", price_paise: null }] });
    expect(r.replayed).toBe(true);
    expect(r.quotesUpdated).toBe(false);
    expect(r.quotesReason).toBeNull();
    expect(r.quotesMissing).toEqual([]);
    expect(r.rows[0]).toMatchObject({ result: "saved", pricePaise: 450000 });
    expect(r.rows[1].result).toBe("refused"); // an unknown word is never read as saved
  });
  it("reads the refused rows of a 409 from the closed extras, and only for a 409", () => {
    const e = new ApiRequestError(409, "conflict", "x", undefined, undefined, undefined, { rows: [{ kind: "catalogue", id: U(1), result: "refused", reason: "removed" }, { kind: "catalogue", id: U(2), result: "not_saved" }] });
    expect(refusedRows(e)?.map((r) => [r.result, r.reason])).toEqual([["refused", "removed"], ["not_saved", null]]);
    expect(refusedRows(new ApiRequestError(500, "x", "x"))).toBeNull();
    expect(refusedRows(new Error("x"))).toBeNull();
  });
  it("refuses a body the API would refuse: no rows, over 100, a bad id or amount", async () => {
    await expect(savePrices("t", U(1), U(2), [])).rejects.toThrow();
    await expect(savePrices("t", U(1), U(2), Array.from({ length: 101 }, (_, i) => ({ kind: "catalogue" as const, id: U(i + 10), price_paise: 1000 })))).rejects.toThrow();
    await expect(savePrices("t", U(1), U(2), [{ kind: "catalogue", id: U(3), price_paise: 50 }])).rejects.toThrow();
    await expect(savePrices("t", U(1), "nope", [{ kind: "catalogue", id: U(3), price_paise: 1000 }])).rejects.toThrow();
  });
});
