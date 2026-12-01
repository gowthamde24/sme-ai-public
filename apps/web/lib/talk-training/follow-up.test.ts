import { describe, expect, it } from "vitest";

import { followUpName, parseFollowUpWith, speaksProblem, speaksToApi } from "./speaks";

describe("who the assistant says will follow up (C1's follow-up contract)", () => {
  it("reads the three choices; an API without the setting, or an odd answer, draws nothing", () => {
    expect(parseFollowUpWith({ value: "owner", name: null, saved: false })).toEqual({ value: "owner", name: null, saved: false });
    expect(parseFollowUpWith({ value: "name", name: "Lakshmi madam", saved: true })).toEqual({ value: "name", name: "Lakshmi madam", saved: true });
    for (const bad of [undefined, null, "owner", { value: "someone" }, { value: "name", name: "" }, { value: "name", name: "x".repeat(41) }]) expect(parseFollowUpWith(bad)).toBeNull();
  });
  it("a name is 1 to 40 characters on one line, as typed", () => {
    expect([followUpName("  Ravi  garu "), followUpName("x".repeat(40))]).toEqual(["Ravi garu", "x".repeat(40)]);
    for (const bad of ["", "   ", "x".repeat(41), "two\nlines", 5]) expect(followUpName(bad)).toBeNull();
  });
  it("is checked and sent in the contract's words", () => {
    expect(speaksProblem({ followUp: { value: "team" } })).toBeNull();
    expect(speaksProblem({ followUp: { value: "name", name: " " } })).toBe("follow_up");
    expect(speaksProblem({ followUp: { value: "boss" } })).toBe("follow_up");
    expect(speaksToApi({ followUp: { value: "owner" } })).toEqual({ follow_up_with: { value: "owner" } });
    expect(speaksToApi({ followUp: { value: "name", name: " Sita " } })).toEqual({ follow_up_with: { value: "name", name: "Sita" } });
  });
});
