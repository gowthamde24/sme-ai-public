import { describe, expect, it } from "vitest";

import { jobStatusWords } from "./types";

describe("the words of a team member's status", () => {
  it("on, with something to look at: says it is on, never that it waits for the OK the owner just gave", () => expect(jobStatusWords({ kind: "speed_to_lead", status: "waiting", enabled: true, needsYou: 1 })).toBe("jobs.status.on_waiting"));
  it("not on yet: waits for the OK", () => expect(jobStatusWords({ kind: "speed_to_lead", status: "waiting", enabled: false, needsYou: 1 })).toBe("jobs.status.waiting"));
  it("on, nothing counted: the API's own word stays", () => expect(jobStatusWords({ kind: "speed_to_lead", status: "waiting", enabled: true, needsYou: 0 })).toBe("jobs.status.waiting"));
  it("an offer that is ready waits for the OK, though its team member is on", () => expect(jobStatusWords({ kind: "offers", status: "waiting", enabled: true, needsYou: 1 })).toBe("jobs.status.waiting"));
  it("the other states are untouched", () => {
    for (const s of ["running", "failed", "done", "paused"] as const) expect(jobStatusWords({ kind: "speed_to_lead", status: s, enabled: s === "running", needsYou: 2 })).toBe(`jobs.status.${s}`);
  });
});
