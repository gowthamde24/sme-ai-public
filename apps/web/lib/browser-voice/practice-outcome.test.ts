import { describe, expect, it } from "vitest";

import { parseServerMessage } from "./protocol";

describe("practice_outcome (C1's practice-call contract)", () => {
  const say = (do_not_call: unknown) => parseServerMessage(JSON.stringify({ type: "practice_outcome", do_not_call }));
  it("reads the two closed words and nothing else", () => {
    expect(say("yes")).toEqual({ type: "practice_outcome", doNotCall: "yes" });
    expect(say("unsure")).toEqual({ type: "practice_outcome", doNotCall: "unsure" });
    for (const bad of ["no", true, null, undefined, "YES"]) expect(say(bad)).toBeNull();
  });
});
