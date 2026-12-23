import { describe, expect, it } from "vitest";

import { lastDays, MAX_CUSTOM_DAYS, performanceQuery, periodHref, periodOf } from "./period";

const NOW = Date.parse("2026-11-13T06:30:00Z"); // Friday 13 Nov 2026, India

describe("the period of the Reports page", () => {
  it("is the last 14 days by default (today and the 13 days before), with the 14 before them as 'previous'", () => {
    const p = periodOf({}, NOW);
    expect(p).toMatchObject({ key: "14", from: "2026-10-31", to: "2026-11-13", previous: { from: "2026-10-17", to: "2026-10-30" } });
    expect(p.days).toHaveLength(14);
    expect(p.days[0]).toBe("2026-10-31");
    expect(p.days[13]).toBe("2026-11-13");
  });
  it("today is one day with yesterday before it; this month runs from the 1st", () => {
    expect(periodOf({ range: "today" }, NOW)).toMatchObject({ key: "today", from: "2026-11-13", to: "2026-11-13", previous: { from: "2026-11-12", to: "2026-11-12" } });
    const m = periodOf({ range: "month" }, NOW);
    expect(m).toMatchObject({ key: "month", from: "2026-11-01", to: "2026-11-13", previous: { from: "2026-10-19", to: "2026-10-31" } });
    expect(m.days).toHaveLength(13);
  });
  it("a custom pair is used when it is real, not in the future, the right way round and not too long", () => {
    expect(periodOf({ range: "custom", from: "2026-11-01", to: "2026-11-05" }, NOW)).toMatchObject({ key: "custom", from: "2026-11-01", to: "2026-11-05" });
    for (const q of [{ from: "2026-11-05", to: "2026-11-01" }, { from: "2026-11-01", to: "2026-11-30" }, { from: "2026-02-30", to: "2026-03-02" }, { from: "2026-01-01", to: "2026-11-13" }, { from: "x", to: "y" }, {}]) {
      expect(periodOf({ range: "custom", ...q }, NOW).key, JSON.stringify(q)).toBe("14");
    }
    expect(MAX_CUSTOM_DAYS).toBe(92);
  });
  it("an unknown range falls back to the default; an array uses its first word", () => {
    expect(periodOf({ range: "year" }, NOW).key).toBe("14");
    expect(periodOf({ range: ["month", "today"] }, NOW).key).toBe("month");
  });
  it("writes its own address", () => {
    expect(periodHref("/b", "14")).toBe("/b/report");
    expect(periodHref("/b", "today")).toBe("/b/report?range=today");
    expect(periodHref("/b", "custom", { from: "2026-11-01", to: "2026-11-05" })).toBe("/b/report?range=custom&from=2026-11-01&to=2026-11-05");
  });
  it("the last 7, 30 or 90 days end today, with as many days before them as 'previous'", () => {
    expect(lastDays(7, NOW)).toMatchObject({ from: "2026-11-07", to: "2026-11-13", previous: { from: "2026-10-31", to: "2026-11-06" } });
    expect(lastDays(90, NOW).days).toHaveLength(90);
    expect(lastDays(30, NOW)).toMatchObject({ from: "2026-10-15", to: "2026-11-13" });
  });
  it("an old Reports address becomes the shortest of 7, 30 (the default) or 90 days that holds its period", () => {
    expect(performanceQuery({}, NOW)).toBe("");
    expect(performanceQuery({ range: "today" }, NOW)).toBe("?days=7");
    expect(performanceQuery({ range: "14" }, NOW)).toBe("");
    expect(performanceQuery({ range: "month" }, NOW)).toBe(""); // from the 1st: 13 days
    expect(performanceQuery({ range: "month" }, Date.parse("2026-11-07T06:30:00Z"))).toBe("?days=7");
    expect(performanceQuery({ range: "month" }, Date.parse("2026-10-31T06:30:00Z"))).toBe("?days=90"); // the 31st day
    expect(performanceQuery({ range: "custom", from: "2026-09-01", to: "2026-09-10" }, NOW)).toBe("?days=90");
  });
});
