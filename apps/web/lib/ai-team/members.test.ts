import { describe, expect, it } from "vitest";

import { clockIn, parseMembers, whenIn } from "./members";

const ID = "33333333-3333-4333-8333-333333333333";
const CALL = "44444444-4444-4444-8444-444444444444";
const API = { members: [{ id: ID, name: "Vani", role_code: "receptionist", status: "on", is_default: true, languages: ["te"], did_today: { calls: 7, answered: 5, interested: 2, minutes: 11 }, last_outcomes: [
  { at: "2026-12-09T10:30:00+05:30", direction: "inbound", state: "completed", category: "interested", outcome: "positive", seconds: 61, call_id: CALL },
  { at: "2026-12-09T09:00:00+05:30", direction: "outbound", state: "no_answer", category: null, outcome: null, seconds: null, call_id: "nope" },
  { at: "bad", direction: "inbound", state: "completed" }, { at: "2026-12-09T08:00:00+05:30", direction: "inbound", state: "weird" }], next_run_at: null }, { id: "x", did_today: {} }] };

describe("what each AI team member did today", () => {
  it("is read by the member's id: the counts and the last calls in closed words (an odd call or a bad member is left out)", () => {
    const m = parseMembers(API)!;
    expect(Object.keys(m)).toEqual([ID]);
    expect(m[ID]).toMatchObject({ calls: 7, answered: 5, interested: 2, minutes: 11 });
    expect(m[ID].last).toEqual([
      { at: "2026-12-09T10:30:00+05:30", inbound: true, state: "completed", category: "interested", seconds: 61, callId: CALL },
      { at: "2026-12-09T09:00:00+05:30", inbound: false, state: "no_answer", category: null, seconds: null, callId: null },
    ]);
    expect(parseMembers({})).toBeNull();
    expect(parseMembers(null)).toBeNull();
  });
  it("the time is India time in the person's language", () => {
    expect(clockIn("2026-12-09T05:00:00Z", "en")).toBe("10:30 am");
  });
  it("a time of today is the clock only; any other day (India time) has its day too (app audit 22 Dec, item 19)", () => {
    const now = Date.parse("2026-12-22T08:00:00Z");
    expect(whenIn("2026-12-22T05:00:00Z", "en", now)).toBe("10:30 am");
    expect(whenIn("2026-12-19T12:44:00Z", "en", now)).toBe("19 Dec, 6:14 pm");
    expect(whenIn("2026-12-21T19:00:00Z", "en", now)).toBe("12:30 am"); // 00:30 on the 22nd in India: today
  });
});
