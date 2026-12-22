import { describe, expect, it } from "vitest";

import app from "@/i18n/strings/app.json";

import { callCategoryKey, callCodeKey } from "./category-word";
import { callSentence, sentenceText } from "./status";

const en = Object.fromEntries(Object.entries(app as Record<string, { en: string }>).map(([k, v]) => [k, v.en]));

describe("a call's 'Visit booked' reads 'Visit asked for' (a call never saves a visit: app audit A1)", () => {
  it("the category and C1's outcome code both point at the asked-for words; any other category keeps its own", () => {
    expect(en[callCategoryKey("visit_booked")]).toBe("Visit asked for");
    expect(en[callCodeKey("category_visit_booked")]).toBe("Visit asked for");
    expect(callCategoryKey("interested")).toBe("outcome.cat.interested");
    expect(callCodeKey("finished")).toBe("oc.finished");
    // C1's new code and category (22 Dec 2026): the same words; an unknown code still falls back safely
    expect(en[callCodeKey("visit_asked")]).toBe("Visit asked for");
    expect(en[callCategoryKey("visit_asked")]).toBe("Visit asked for");
    expect(callCodeKey("a_code_from_tomorrow")).toBe("oc.a_code_from_tomorrow");
  });
  it("the calls table's sentence says it, from the API's code or from the category", () => {
    const row = { state: "completed", live: false, summaryShort: null, outcome: null, refuseReason: null } as const;
    expect(sentenceText(callSentence({ ...row, outcomeSentence: "Visit booked", outcomeCode: "category_visit_booked", category: "visit_booked" }), en, () => "")).toBe("Visit asked for");
    expect(sentenceText(callSentence({ ...row, outcomeSentence: null, category: "visit_booked" }), en, () => "")).toBe("Visit asked for");
    expect(sentenceText(callSentence({ ...row, outcomeSentence: "Visit asked for", outcomeCode: "visit_asked", category: "visit_asked" }), en, () => "")).toBe("Visit asked for");
    expect(sentenceText(callSentence({ ...row, outcomeSentence: "Something new", outcomeCode: "a_code_from_tomorrow", category: null }), en, () => "")).toBe("Something new");
  });
});
