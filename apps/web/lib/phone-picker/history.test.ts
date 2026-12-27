import { describe, expect, it } from "vitest";

import { parseHistory } from "./history";

describe("parseHistory", () => {
  it("reads C1's answer and refuses a broken one", () => {
    const h = parseHistory({ id: "x", number: "+914071234567", display: "x", bought_on: "2026-11-15T05:00:00Z", rent: { status: "active", price_paise: 49900, paid_until: "2027-01-14T18:29:59Z" }, calls: { total: 3, answered: 2, last_30_days: 1, inbound: 2, outbound: 1, last_at: null } });
    expect(h?.rent?.pricePaise).toBe(49900);
    expect(h?.calls).toEqual({ total: 3, answered: 2, last30: 1, inbound: 2, outbound: 1, lastAt: null });
    expect(parseHistory({ bought_on: "nope" })).toBeNull();
    expect(parseHistory({ bought_on: "2026-11-15T05:00:00Z", rent: null })?.rent).toBeNull();
    expect(parseHistory({ bought_on: "2026-11-15T05:00:00Z", rent: { status: "weird", price_paise: 1, paid_until: "2027-01-14T18:29:59Z" } })?.rent).toBeNull();
    expect(parseHistory(null)).toBeNull();
  });
});
