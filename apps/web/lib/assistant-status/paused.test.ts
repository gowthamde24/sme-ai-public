import { describe, expect, it } from "vitest";

import { parseStatus } from "./types";

describe("a paused assistant (C1's assistant-status.md, 28 Nov 2026)", () => {
  it("reads state paused, and held_by_support when support did it", () => {
    expect(parseStatus({ state: "paused", can_go_live: true, missing: [], using_defaults: [] })).toEqual({ state: "paused", canGoLive: true, missing: [], usingDefaults: [] });
    expect(parseStatus({ state: "paused", can_go_live: true, missing: [], held_by_support: true })?.heldBySupport).toBe(true);
    expect(parseStatus({ state: "live", can_go_live: true, missing: [], held_by_support: false })).not.toHaveProperty("heldBySupport");
    expect(parseStatus({ state: "asleep", can_go_live: true, missing: [] })).toBeNull();
  });
});
