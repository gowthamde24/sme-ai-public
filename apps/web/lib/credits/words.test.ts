import { describe, expect, it } from "vitest";

import { rupeesInWords, wholeInWords } from "./words";

describe("an amount in words, Indian numbering", () => {
  it.each([
    [0, "Zero"],
    [19, "Nineteen"],
    [590, "Five Hundred Ninety"],
    [1180, "One Thousand One Hundred Eighty"],
    [120_050, "One Lakh Twenty Thousand Fifty"],
    [25_00_000, "Twenty Five Lakh"],
    [1_00_00_000, "One Crore"],
  ])("%i is %s", (n, words) => expect(wholeInWords(n)).toBe(words));
  it("rupees and paise, whole rupees without paise", () => {
    expect(rupeesInWords(59_000)).toBe("Rupees Five Hundred Ninety only");
    expect(rupeesInWords(39_294)).toBe("Rupees Three Hundred Ninety Two and Ninety Four Paise only");
    expect(rupeesInWords(-1)).toBe("");
  });
});
