import { afterEach, describe, expect, it, vi } from "vitest";

import { getStatement, isDay, parseStatement, rangeOf } from "./credits";

const T = "11111111-1111-4111-8111-111111111111";
afterEach(() => vi.unstubAllGlobals());
const stub = (body: unknown) => {
  const f = vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", f);
  return f;
};

describe("the statement's period (from, to)", () => {
  it("a period is sent as from and to (and the cursor with it); no period sends neither", async () => {
    const f = stub({ items: [], has_more: false, next_before: null, balance_text: "₹5" });
    await getStatement("tok", T, null, { from: "2026-11-01", to: "2026-11-30" });
    const url = new URL(String((f.mock.calls[0] as unknown[])[0]), "http://x");
    expect(url.searchParams.get("from")).toBe("2026-11-01");
    expect(url.searchParams.get("to")).toBe("2026-11-30");
    expect(url.searchParams.get("limit")).toBe("20");
    await getStatement("tok", T, "cur1", { from: "2026-11-01", to: "2026-11-30" });
    expect(new URL(String((f.mock.calls[1] as unknown[])[0]), "http://x").searchParams.get("before")).toBe("cur1");
    await getStatement("tok", T, null);
    const plain = new URL(String((f.mock.calls[2] as unknown[])[0]), "http://x");
    expect(plain.searchParams.has("from") || plain.searchParams.has("to")).toBe(false);
  });
  it("the opening and closing lines are read when the API sends them, else null", () => {
    expect(parseStatement({ items: [], has_more: false, next_before: null, balance_text: "₹5", opening_text: "₹100", closing_text: "₹80" })).toMatchObject({ openingText: "₹100", closingText: "₹80" });
    expect(parseStatement({ items: [], has_more: false, next_before: null, balance_text: "₹5" })).toMatchObject({ openingText: null, closingText: null });
  });
  it("only two real calendar days, the first not after the second, make a period", () => {
    expect(rangeOf("2026-11-01", "2026-11-30")).toEqual({ from: "2026-11-01", to: "2026-11-30" });
    expect(rangeOf("2026-11-05", "2026-11-05")).toEqual({ from: "2026-11-05", to: "2026-11-05" });
    for (const [a, b] of [["2026-11-30", "2026-11-01"], ["2026-02-30", "2026-03-01"], ["2026-13-01", "2026-13-02"], ["nope", "2026-11-01"], ["2026-11-01", undefined], [20261101, "2026-11-02"], ["2026-1-1", "2026-11-02"]] as const) expect(rangeOf(a, b)).toBeNull();
    expect(isDay("2028-02-29")).toBe(true);
    expect(isDay("2026-02-29")).toBe(false);
  });
});
