import { describe, expect, it } from "vitest";

import { blankAt, fillBlanks, keepWhole, outsideBlank, spansOf, toShown, toStored, wholeBlank } from "./message-blanks";

const W = { 1: "Customer's name", 2: "Your business name", 3: "Visit day and time" };
const TE = { 1: "కస్టమర్ పేరు", 2: "మీ బిజినెస్ పేరు", 3: "విజిట్ రోజు, టైమ్" };
const NAME = "[Customer's name]";

describe("the blanks of a message as a person sees them", () => {
  it("stored to shown and back, in any language, with other brackets left alone", () => {
    const body = "నమస్తే {{1}} గారు, {{2}} లో {{3}} కి. [10% off] {{1}}!";
    for (const w of [W, TE]) {
      expect(toShown(body, w)).not.toMatch(/\{\{/);
      expect(toStored(toShown(body, w), w)).toBe(body);
    }
    expect(fillBlanks("Hi {{1}} from {{2}}", { 1: "Ravi", 2: "$& Co", 3: "" })).toBe("Hi Ravi from $& Co");
  });
  it("Backspace and Delete take a whole blank, and an ordinary letter stays ordinary", () => {
    const text = `Hi ${NAME}, ok`;
    const span = spansOf(text, W)[0];
    expect(text.slice(span.from, span.to)).toBe(NAME);
    expect(wholeBlank(text, span.to, "Backspace", W)).toEqual(span);
    expect(wholeBlank(text, span.from, "Backspace", W)).toBeNull();
    expect(wholeBlank(text, span.from, "Delete", W)).toEqual(span);
    expect(wholeBlank(text, span.to, "Delete", W)).toBeNull();
  });
  it("the caret steps over a blank, both ways", () => {
    const text = `Hi ${NAME}, ok`;
    const { from, to } = spansOf(text, W)[0];
    expect(outsideBlank(text, from + 1, from, W)).toBe(to);
    expect(outsideBlank(text, to - 1, to, W)).toBe(from);
    expect(outsideBlank(text, from + 2, from + 2, W)).toBe(from);
    expect(outsideBlank(text, 1, 0, W)).toBe(1);
  });
  it("an edit that broke a blank (a phone keyboard's own backspace) takes the rest of it; any other edit is left as typed", () => {
    const text = `Hi ${NAME}, ok`;
    const { to } = spansOf(text, W)[0];
    expect(keepWhole(text, text.slice(0, to - 1) + text.slice(to), to - 1, W)).toEqual({ text: "Hi , ok", caret: 3 });
    expect(keepWhole(text, `Hi ${NAME}s, ok`, to + 1, W).text).toBe(`Hi ${NAME}s, ok`);
    // the same sign typed right before or after a blank is not mistaken for a change inside it
    expect(keepWhole(text, `Hi [${NAME}, ok`, 4, W).text).toBe(`Hi [${NAME}, ok`);
    expect(keepWhole(text, `Hi ${NAME}], ok`, to + 1, W).text).toBe(`Hi ${NAME}], ok`);
    // a selection that cut a blank in half, typed over
    expect(keepWhole(text, "Hx's name], ok", 2, W)).toEqual({ text: "Hx, ok", caret: 2 });
    expect(keepWhole(text, "", 0, W).text).toBe("");
  });
  it("a blank gets a space where a word would touch it", () => {
    expect(blankAt("Hello", 5, 5, 1, W)).toBe(` ${NAME}`);
    expect(blankAt("Hello ", 6, 6, 1, W)).toBe(NAME);
    expect(blankAt("Helloyou", 5, 5, 1, W)).toBe(` ${NAME} `);
    expect(blankAt(", ok", 0, 0, 1, W)).toBe(NAME);
  });
});
