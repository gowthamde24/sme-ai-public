// @vitest-environment node
import { describe, expect, it } from "vitest";

import { CALLER_ADDRESSES, parseCallerAddress, speaksProblem, speaksToApi } from "./speaks";

const raw = (over: Record<string, unknown> = {}) => ({ value: "when_clear", default: "when_clear", saved: false, languages: ["te"], options: ["when_clear", "andi_only"], ...over });

describe("how the assistant addresses callers (how-assistant-speaks.md, 1 Dec 2026)", () => {
  it("there are exactly two ways: never \"always sir\" or \"always madam\"", () => {
    expect([...CALLER_ADDRESSES]).toEqual(["when_clear", "andi_only"]);
  });
  it("reads the API's answer", () => {
    expect(parseCallerAddress(raw())).toEqual({ value: "when_clear", saved: false });
    expect(parseCallerAddress(raw({ value: "andi_only", saved: true }))).toEqual({ value: "andi_only", saved: true });
  });
  it("is null, so nothing is drawn, without the field, with another value, without both choices or without Telugu", () => {
    for (const bad of [undefined, null, "andi_only", {}, raw({ value: "always_sir" }), raw({ options: ["when_clear"] }), raw({ options: undefined }), raw({ languages: ["hi"] }), raw({ languages: undefined })]) expect(parseCallerAddress(bad), JSON.stringify(bad)).toBeNull();
  });
  it("sends the contract's own key and words; null goes back to the usual way; left out when not changed", () => {
    expect(speaksToApi({ callerAddress: "andi_only" })).toEqual({ caller_address: "andi_only" });
    expect(speaksToApi({ callerAddress: null })).toEqual({ caller_address: null });
    expect(speaksToApi({ tone: "friendly" })).toEqual({ tone: "friendly" });
  });
  it("refuses any other word before it leaves the web", () => {
    for (const ok of ["when_clear", "andi_only", null]) expect(speaksProblem({ callerAddress: ok })).toBeNull();
    for (const bad of ["always_sir", "always_madam", "", 1]) expect(speaksProblem({ callerAddress: bad }), String(bad)).toBe("caller_address");
  });
});
