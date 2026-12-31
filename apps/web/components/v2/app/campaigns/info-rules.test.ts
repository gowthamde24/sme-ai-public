import { describe, expect, it } from "vitest";

import { INFO_MAX, hasBraces, linkInText, mentionsChildName, readLink } from "./info-rules";

describe("the link of an information message", () => {
  it("may be empty, or one plain https address", () => {
    expect(readLink("")).toEqual({ ok: true, link: null });
    expect(readLink("  ")).toEqual({ ok: true, link: null });
    expect(readLink("https://forms.example.org/quiz/7")).toEqual({ ok: true, link: "https://forms.example.org/quiz/7" });
  });
  it("is never http, never a shortener, never a half address", () => {
    expect(readLink("http://forms.example.org")).toEqual({ ok: false, problem: "not_https" });
    for (const s of ["https://bit.ly/abc", "https://www.tinyurl.com/x", "https://t.co/q", "https://go.is.gd/z"]) expect(readLink(s), s).toEqual({ ok: false, problem: "shortener" });
    expect(readLink("forms.example.org")).toEqual({ ok: false, problem: "bad" });
    expect(readLink("https://a b.example")).toEqual({ ok: false, problem: "bad" });
    expect(readLink("ftp://x.example")).toEqual({ ok: false, problem: "not_https" });
  });
  it("has no password or user in the address", () => {
    expect(readLink("https://user:pass@forms.example.org/x")).toEqual({ ok: false, problem: "bad" });
  });
  it("is kept out of the text itself", () => {
    expect(linkInText("see https://x.example")).toBe(true);
    expect(linkInText("see www.x.example")).toBe(true);
    expect(linkInText("School closed on Monday")).toBe(false);
    expect(INFO_MAX).toBe(300);
  });
});

describe("braces are refused in any text, the link field too (marks have their own table: marks-rules.test.ts)", () => {
  it("braces", () => {
    for (const t of ["Hi {{name}}", "a { b", "x }", "https://example.org/{x}"]) expect(hasBraces(t), t).toBe(true);
    expect(hasBraces("Plain text (with brackets) [and more]")).toBe(false);
  });
});

describe("a text that seems to name one child is only a warning", () => {
  it("warns on a first name of the class (whole word; other scripts inside the text), ignores very short names", () => {
    expect(mentionsChildName("Meena was absent", ["Meena Rao", "Ravi"].map((n) => n.split(" ")[0]))).toBe(true);
    expect(mentionsChildName("meena's mother please come", ["Meena"])).toBe(true);
    expect(mentionsChildName("Bring a colour pencil box", ["Ai"])).toBe(false);
    expect(mentionsChildName("Bring a notebook", ["Meena"])).toBe(false);
    expect(mentionsChildName("Meenakshi hall", ["Meena"])).toBe(false); // (a bigger word)
    expect(mentionsChildName("రవి ని పంపండి", ["రవి"])).toBe(true);
    // endings in Telugu and Kannada are the same name; the word for Sunday is not
    expect(mentionsChildName("రవికి ఈ మెసేజ్", ["రవి"])).toBe(true);
    expect(mentionsChildName("రవిని పంపండి", ["రవి"])).toBe(true);
    expect(mentionsChildName("ರವಿಗೆ ಹೇಳಿ", ["ರವಿ"])).toBe(true);
    for (const w of ["ರವಿಯನ್ನು ಕರೆಯಿರಿ", "ರವಿಯಿಂದ ಹೇಳಿ", "ರವಿಯ ಅಮ್ಮ", "ರವಿಗೆ ಹೇಳಿ"]) expect(mentionsChildName(w, ["ರವಿ"]), w).toBe(true);
    for (const w of ["ಕಾರ್ತಿಕನಿಗೆ ಹೇಳಿ", "ಕಾರ್ತಿಕನನ್ನು ಕರೆಯಿರಿ"]) expect(mentionsChildName(w, ["ಕಾರ್ತಿಕ"]), w).toBe(true); // (a name ending in ಕ takes ನಿಗೆ / ನನ್ನು)
    expect(mentionsChildName("రవివారం సెలవు", ["రవి"])).toBe(false);
    expect(mentionsChildName("ರವಿವಾರ ರಜೆ", ["ರವಿ"])).toBe(false);
  });
});
