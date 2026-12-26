import { describe, expect, it } from "vitest";

import { indiaHhmm } from "@/components/v2/app/today/time";

import { clockWord, timeInIndia } from "./clock-words";

describe("times the way the shop says them", () => {
  it("an hour of the API: 7 pm, 10:30 am, midnight; anything else stays as it is", () => {
    expect(["19:00", "10:30", "00:00", "12:00", "24:00", "9:00", "soon", ""].map(clockWord)).toEqual(["7 pm", "10:30 am", "12 am", "12 pm", "12 am", "9 am", "soon", ""]);
  });
  it("a moment in India time, across the day line too", () => {
    expect(timeInIndia("2026-12-25T13:30:00Z")).toBe("7 pm");
    expect(timeInIndia(Date.parse("2026-12-25T18:35:59Z"))).toBe("12:05 am");
  });
  it("what the machine reads (a slot, an address) keeps 24 hours", () => {
    expect(indiaHhmm("2026-12-25T13:30:00Z")).toBe("19:00");
    expect(indiaHhmm("2026-12-25T18:35:00Z")).toBe("00:05");
  });
});
