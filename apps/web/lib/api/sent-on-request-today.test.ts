import { describe, expect, it } from "vitest";

import { parseSentOnRequest, parseToday } from "./today";

describe("Today's 'N sent on request today' (C1, 2 Dec 2026)", () => {
  it("reads the count and the server's own sentence; nothing, zero, or an odd answer is no line", () => {
    expect(parseSentOnRequest({ count: 3, sentence: " 3 sent on request today " })).toEqual({ count: 3, sentence: "3 sent on request today" });
    for (const bad of [null, undefined, {}, { count: 0, sentence: "0 sent" }, { count: 3, sentence: "" }, { count: "3", sentence: "x" }, { count: 3, sentence: "x".repeat(121) }, []]) expect(parseSentOnRequest(bad), JSON.stringify(bad)).toBeNull();
  });
  it("is on the Today answer only when the API sent the field", () => {
    const base = { cards: { waiting: 0, money_held_paise: 0, orders_open: 0 }, needs_you: [], recent: [] };
    expect(parseToday({ ...base, sent_on_request: { count: 2, sentence: "2 sent on request today" } }).sentOnRequest).toEqual({ count: 2, sentence: "2 sent on request today" });
    expect(parseToday({ ...base, sent_on_request: null }).sentOnRequest).toBeNull();
    expect("sentOnRequest" in parseToday(base)).toBe(false);
  });
});
