import { describe, expect, it } from "vitest";

import { markWords } from "./search-marks";

const flat = (p: ReturnType<typeof markWords>) => p.map((x) => (x.hit ? `[${x.text}]` : x.text)).join("");

describe("marking the searched words in a line", () => {
  it("marks a word where a word starts, any case, and keeps the rest as it is", () => {
    expect(flat(markWords("I want a Silk saree for Sunday", "silk saree"))).toBe("I want a [Silk] [saree] for Sunday");
    expect(flat(markWords("sarees and Saree", "sar"))).toBe("[sar]ees and [Sar]ee");
  });
  it("does not mark the middle of a word", () => {
    expect(flat(markWords("disarray", "sar"))).toBe("disarray");
  });
  it("works for Telugu: the start of a word, not after a vowel sign", () => {
    expect(flat(markWords("నాకు చీరలు కావాలి", "చీర"))).toBe("నాకు [చీర]లు కావాలి");
    expect(flat(markWords("ఈరలు", "ర"))).toBe("ఈరలు");
  });
  it("letters that mean something in a pattern are plain letters", () => {
    expect(flat(markWords("price (a+b) is 5.5", "(a+b) 5.5"))).toBe("price [(a+b)] is [5.5]");
    expect(flat(markWords("anything", ".*"))).toBe("anything");
  });
  it("an empty search or an empty line marks nothing; the pieces always join back to the line", () => {
    expect(markWords("hello", "  ")).toEqual([{ text: "hello", hit: false }]);
    expect(markWords("", "x")).toEqual([{ text: "", hit: false }]);
    const line = "a b a b";
    expect(markWords(line, "a b").map((p) => p.text).join("")).toBe(line);
  });
});
