import { describe, expect, it } from "vitest";

import { nightLine } from "@/components/v2/app/whatsapp/night-line";

import { goesWhen, isDeleted } from "./when";

/** A message held for the night says when it goes, in India time (owner, 25 Dec 2026); a message the customer deleted says so in our words. */
const t = (k: string, v?: Record<string, string | number>) => `${k}${v ? ` ${JSON.stringify(v)}` : ""}`;
describe("when a held message goes", () => {
  const evening = Date.parse("2026-12-25T17:30:00Z"); // 23:00 in India
  const afterMidnight = Date.parse("2026-12-25T19:00:00Z"); // 00:30 on the 26th in India
  const nine = "2026-12-26T03:30:00Z"; // 09:00 on the 26th in India
  it("tomorrow before midnight, today after it, at 9:00 India time; a time in the past is nothing", () => {
    expect(goesWhen(nine, evening)).toEqual({ day: "tomorrow", time: "9 am" });
    expect(goesWhen(nine, afterMidnight)).toEqual({ day: "today", time: "9 am" });
    expect(goesWhen(nine, Date.parse("2026-12-26T04:00:00Z"))).toBeNull();
    expect(goesWhen("not a time", evening)).toBeNull();
  });
  it("the thread's line: with goes_at the time; quiet hours without one 'waits for the morning'; other states their usual word", () => {
    const now = Date.now();
    const soon = new Date(now + 3600_000).toISOString();
    expect(nightLine({ status: "queued", reason: "quiet_hours", goesAt: soon }, t)).toMatch(/^wa\.goes\.(today|tomorrow|at) /);
    expect(nightLine({ status: "queued", reason: "quiet_hours", goesAt: null }, t)).toBe("wa.goes.morning");
    expect(nightLine({ status: "queued", reason: "auto_allowed", goesAt: null }, t)).toBeNull();
    expect(nightLine({ status: "sent", reason: null, goesAt: soon }, t)).toBeNull();
  });
  it("a deleted message: the API's kind, or the old placeholder texts", () => {
    expect(isDeleted("deleted", "anything")).toBe(true);
    expect(isDeleted(null, "[revoke]")).toBe(true);
    expect(isDeleted(undefined, " [message deleted] ")).toBe(true);
    expect(isDeleted(null, "I revoke my order")).toBe(false);
  });
});
