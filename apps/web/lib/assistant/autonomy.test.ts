import { describe, expect, it } from "vitest";

import { autonomyChoice } from "./autonomy";

describe("what it may do on its own: a reading of two stored settings", () => {
  it("replies on + visits wait = answer routine questions; replies on + visits alone = answer and book visits", () => {
    expect(autonomyChoice(true, "needs_ok")).toBe("routine");
    expect(autonomyChoice(true, "alone")).toBe("visits");
  });
  it("replies off + visits wait = ask me about everything; replies off + visits alone is none of the three (custom, said as it is)", () => {
    expect(autonomyChoice(false, "needs_ok")).toBe("ask");
    expect(autonomyChoice(false, "alone")).toBe("custom");
  });
  it("an unknown visits setting is not claimed either way; an unknown switch leaves the choice unknown", () => {
    expect(autonomyChoice(true, null)).toBe("routine");
    expect(autonomyChoice(false, null)).toBe("ask");
    expect(autonomyChoice(null, "alone")).toBeNull();
    expect(autonomyChoice(null, null)).toBeNull();
  });
});
