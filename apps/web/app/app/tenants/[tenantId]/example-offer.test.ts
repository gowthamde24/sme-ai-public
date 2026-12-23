import { describe, expect, it } from "vitest";

import { quietShop, showExample } from "./example-offer";

/** Today's example-data offer only while the shop has no real activity at all (planner, 23 Dec 2026). */
const EMPTY = { answer: "not_live" as const, calls: [] as string[], newLeads: 0, results: { stages: [], costs: [] } };

describe("the example-data offer", () => {
  it("a new empty shop (not live, no calls, no leads) gets the offer; a number already working but not live too", () => {
    expect(quietShop(EMPTY)).toBe(true);
    expect(quietShop({ ...EMPTY, answer: "line_on" })).toBe(true);
    expect(quietShop({ ...EMPTY, results: null })).toBe(true); // (results not read: the menu's lead count decides)
    expect(showExample({ loaded: false }, true, quietShop(EMPTY))).toBe(true);
  });
  it("a live shop with real calls gets no offer; live alone, calls alone or leads alone are enough to take it away", () => {
    expect(showExample({ loaded: false }, true, quietShop({ ...EMPTY, answer: "ready", calls: ["2026-12-22T05:00:00Z"] }))).toBe(false);
    expect(quietShop({ ...EMPTY, answer: "ready" })).toBe(false);
    expect(quietShop({ ...EMPTY, answer: "paused" })).toBe(false);
    expect(quietShop({ ...EMPTY, calls: ["2026-12-22T05:00:00Z"] })).toBe(false);
    expect(quietShop({ ...EMPTY, newLeads: 2 })).toBe(false);
    expect(quietShop({ ...EMPTY, results: { stages: [{ id: "leads", value: 3, width: 100 }] as never, costs: [] } })).toBe(false);
  });
  it("unknown facts get no offer: the assistant's status, the calls, the lead count or the results that could not be read", () => {
    expect(quietShop({ ...EMPTY, answer: null })).toBe(false);
    expect(quietShop({ ...EMPTY, calls: null })).toBe(false);
    expect(quietShop({ ...EMPTY, newLeads: null })).toBe(false);
    expect(quietShop({ ...EMPTY, results: { stages: [], costs: [], unread: true } })).toBe(false);
    expect(showExample(null, true, true)).toBe(false); // (no example status: no banner at all)
  });
  it("example data already loaded keeps its banner (the Remove) whatever the facts say", () => {
    expect(showExample({ loaded: true }, true, false)).toBe(true);
    expect(showExample({ loaded: true }, false, false)).toBe(true);
    expect(showExample({ loaded: false }, false, true)).toBe(false); // (a business type without example data is never offered it)
  });
});
