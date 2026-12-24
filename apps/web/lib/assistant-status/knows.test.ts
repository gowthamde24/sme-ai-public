import { describe, expect, it } from "vitest";

import { parseKnows } from "./knows";

describe("phone-knows: C1's answer, checked", () => {
  it("reads the counts, what is missing in the API's order, and ready", () => {
    expect(parseKnows({ price_rows: 4, catalogue_items: 30, faq_answers: 2, notes_lines: 1, has_hours: true, missing: ["price_list", "answers"], ready: false, message: "Add your prices" })).toEqual({ priceRows: 4, catalogueItems: 30, listItems: 0, faqAnswers: 2, notesLines: 1, hasHours: true, missing: ["price_list", "answers"], ready: false });
  });
  it("the items of the owner's own lists: read when the API says them, 0 when it does not know (null) or is older", () => {
    const base = { price_rows: 2, catalogue_items: 0, faq_answers: 0, missing: [], ready: true };
    expect(parseKnows({ ...base, list_items: 19 })?.listItems).toBe(19);
    expect(parseKnows({ ...base, list_items: null })?.listItems).toBe(0);
    expect(parseKnows(base)?.listItems).toBe(0);
  });
  it("a count that is not a whole number is 0; a word it does not know, or a missing field, is no line at all", () => {
    expect(parseKnows({ price_rows: -1, catalogue_items: "3", faq_answers: 1.5, missing: [], ready: true })).toMatchObject({ priceRows: 0, catalogueItems: 0, faqAnswers: 0, ready: true });
    expect(parseKnows({ missing: ["tax"], ready: false })).toBeNull();
    expect(parseKnows({ missing: [] })).toBeNull();
    expect(parseKnows(null)).toBeNull();
  });
});
