import { describe, expect, it } from "vitest";

import { COMPLAINT_KINDS, complaintLevel, parseComplaint } from "./complaints";

describe("call complaints (C1's call-compliance.md)", () => {
  it("the three kinds are the API's closed words", () => {
    expect([...COMPLAINT_KINDS]).toEqual(["to_business", "telecom_provider", "regulator"]);
  });
  it("reads the answer: how many in ten days, the warning from 3 and the pause from 5", () => {
    expect(parseComplaint({ id: "c1", complaints_10d: 1, warn: false, paused: false })).toEqual({ id: "c1", complaints10d: 1, warn: false, paused: false });
    expect(parseComplaint({ id: "c1", complaints_10d: 3, warn: true, paused: false })).toMatchObject({ warn: true, paused: false });
    expect(parseComplaint({ id: "c1", complaints_10d: 5, warn: true, paused: true })).toMatchObject({ warn: true, paused: true });
  });
  it("a pause is always also a warning, even if the API left `warn` out", () => {
    expect(parseComplaint({ id: "c1", complaints_10d: 5, paused: true })).toMatchObject({ warn: true, paused: true });
  });
  it("the level is the most serious one", () => {
    expect(complaintLevel({ id: "a", complaints10d: 1, warn: false, paused: false })).toBe("recorded");
    expect(complaintLevel({ id: "a", complaints10d: 3, warn: true, paused: false })).toBe("warn");
    expect(complaintLevel({ id: "a", complaints10d: 5, warn: true, paused: true })).toBe("paused");
  });
  it("an answer that is not the shape is no answer (never half-shown)", () => {
    for (const bad of [null, [], {}, { id: "", complaints_10d: 1 }, { id: "c", complaints_10d: -1 }, { id: "c", complaints_10d: 1.5 }, { id: "c", complaints_10d: "3" }, { id: "x".repeat(65), complaints_10d: 1 }]) expect(parseComplaint(bad)).toBeNull();
  });
});
