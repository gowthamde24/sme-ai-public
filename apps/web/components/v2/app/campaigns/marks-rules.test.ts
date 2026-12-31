import { describe, expect, it } from "vitest";

import cases from "./marks-cases.json";
import { marksReason } from "./marks-rules";

describe("marks in a free text: ONE table (marks-cases.json), the API checks the same", () => {
  it.each(cases.refused)("refuses: %s", (text) => { expect(marksReason(text), text).not.toBeNull(); });
  it.each(cases.allowed)("allows: %s", (text) => { expect(marksReason(text), text).toBeNull(); });
  it("known, passes (the name warning covers them): a name and a number cannot be told from a label", () => {
    for (const text of cases.known_passes) expect(marksReason(text), text).toBeNull();
  });
  it("says which rule broke", () => {
    expect(marksReason("Ravi 35/100")).toBe("fraction");
    expect(marksReason("Ravi scored 82")).toBe("scored");
    expect(marksReason("Grade A for Ravi")).toBe("grade_letter");
    expect(marksReason("Maths marks are out")).toBe("marks_word");
  });
});
