import { describe, expect, it } from "vitest";

import { parseLimits } from "@/lib/api/limits";

import { nightWords } from "./night";

const t = (k: string, v: Record<string, string> = {}) => ({ "sg.v.night.messages": "No messages between {from} and {to}.", "sg.v.night.calls": "No calls outside {from} to {to}.", "sg.v.night.nocalls": "No calls go out at the moment." })[k]!.replace(/\{(\w+)\}/g, (_m, n: string) => v[n] ?? "");
const body = (over: Record<string, unknown> = {}) => ({ workspace: { on: true, platform_on: true }, assistant_saved: true, kinds: [], caps: [], quiet_hours: { messages: { start_hour: 21, end_hour: 9 }, calls: { days: [1, 2, 3, 4, 5, 6], from_minute: 540, to_minute: 1320, source: "assistant", can_tighten: true } }, ...over });

describe("ONE line about the night", () => {
  it("uses the API's own `effective` hours (the call hours already cut to the law's window)", () => {
    const l = parseLimits(body({ effective: { messages: { quiet_start_hour: 21, quiet_end_hour: 9, source: "outbox_settings" }, calls: { days: [1, 2, 3, 4, 5, 6], from_minute: 600, to_minute: 1140, holidays: [], narrowed_by: "law" }, notes: [] } }));
    expect(l.effective).toEqual({ messages: { start: 21, end: 9 }, calls: { days: [1, 2, 3, 4, 5, 6], from: 600, to: 1140, narrowedBy: "law" } });
    expect(nightWords(l, t)).toBe("No messages between 9 pm and 9 am. No calls outside 10 am to 7 pm.");
  });
  it("an API that does not send `effective` yet: the same line from the quiet hours and the call hours cut to the law's 10:00 to 21:00 here", () => {
    const l = parseLimits(body());
    expect(l.effective).toBeNull();
    expect(nightWords(l, t)).toBe("No messages between 9 pm and 9 am. No calls outside 10 am to 9 pm.");
  });
  it("hours wholly outside the law's window mean no calls go (an empty window), said plainly", () => {
    const l = parseLimits(body({ effective: { messages: { quiet_start_hour: 21, quiet_end_hour: 9 }, calls: { days: [1], from_minute: 600, to_minute: 600, narrowed_by: "law" } } }));
    expect(nightWords(l, t)).toBe("No messages between 9 pm and 9 am. No calls go out at the moment.");
  });
  it("nothing read is no line (the row says so; nothing is guessed); a bad `effective` is dropped, not half drawn", () => {
    expect(nightWords(null, t)).toBeNull();
    const l = parseLimits(body({ quiet_hours: null, effective: { messages: { quiet_start_hour: "x" }, calls: { from_minute: -5, to_minute: 99999 } } }));
    expect(l.effective).toEqual({ messages: null, calls: null });
    expect(nightWords(l, t)).toBeNull();
  });
});
