import { describe, expect, it } from "vitest";

import { hoursPlace } from "./hours-place";

describe("where the calling hours are changed", () => {
  it("the call settings' own hours win when they exist: that part opens, unfolded", () => expect(hoursPlace("/t", "call_settings")).toBe("/t/settings/all?section=assistant&open=calls#advanced"));
  it("else the assistant's hours, also when nothing is saved yet", () => {
    for (const from of ["assistant", "default"] as const) expect(hoursPlace("/t", from)).toBe("/t/settings/all?section=assistant#behaviour");
  });
});
