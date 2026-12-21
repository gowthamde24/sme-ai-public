import { describe, expect, it } from "vitest";

import { parsePlanRule } from "./plan-rule";

const WIRE = { sources: [{ source: "website_form", label: "Website form" }], source: "website_form", action: "call_within_minutes", within_minutes: 0, goal: "quote", channel: "call", language: "te", questions: ["Which saree?", " "], hours: { days: [1, 2, 3, 4, 5, 6], from_minute: 600, to_minute: 1140 }, asked_hours: null };

describe("the rule a plan asks for (C1's contract, 21 Dec 2026)", () => {
  it("fills the form: the source, how fast, the goal, the language and the questions", () => {
    expect(parsePlanRule(WIRE)).toEqual({ sources: ["website_form"], source: "website_form", withinMinutes: 0, goal: "quote", channel: "call", language: "te", questions: ["Which saree?"], hours: { fromMinute: 600, toMinute: 1140 }, askedHours: null });
  });
  it("several sources and none chosen: the Owner picks; other hours are said only when they differ", () => {
    const r = parsePlanRule({ ...WIRE, source: null, sources: [{ source: "website_form" }, { source: "meta_lead_ads" }, { source: "somewhere_new" }], asked_hours: { from_minute: 540, to_minute: 1260 } });
    expect(r).toMatchObject({ sources: ["website_form", "meta_lead_ads"], source: null, askedHours: { fromMinute: 540, toMinute: 1260 } });
    expect(parsePlanRule({ ...WIRE, asked_hours: { from_minute: 600, to_minute: 1140 } })?.askedHours).toBeNull();
  });
  it("a value this app does not know is left to the form's own default; no rule is null", () => {
    expect(parsePlanRule({ ...WIRE, goal: "fly", channel: "whatsapp", language: "xx", within_minutes: 900, questions: "no" })).toMatchObject({ goal: null, channel: null, language: null, withinMinutes: 0, questions: [] });
    for (const v of [null, undefined, "x", []]) expect(parsePlanRule(v)).toBeNull();
  });
});
