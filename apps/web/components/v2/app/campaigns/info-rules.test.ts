import { describe, expect, it } from "vitest";

import { INFO_MAX, hasBraces, linkInText, mentionsChildName, mentionsMarks, readLink } from "./info-rules";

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

describe("marks in a free text are refused (one table, in four languages); everyday words are not", () => {
  const REFUSED = [
    "Maths marks are out", "Ravi 35/100", "Ravi got 35 / 50", "35 out of 100", "scored 82 in maths", "Marksheet is ready", "mark sheet on Friday", "Rank 3 in class", "3rd rank this term", "Report card day",
    "ఈ రోజు మార్కులు వచ్చాయి", "మార్క్స్ వచ్చాయి", "అంకగణితం కాదు, मार्क्स आ गए", "अंक आ गए हैं", "मार्क्स देखिए", "ಅಂಕ ಬಂದಿದೆ", "ಅಂಕಗಳು ಬಂದಿವೆ", "ಮಾರ್ಕ್ಸ್ ಬಂದಿದೆ",
  ];
  const ALLOWED = [
    "Grade 5 annual day", "100% attendance day", "100 percent attendance", "out of the bag", "Please mark the date", "Meeting on 5/10 at school", "Fee due 05/01/2027", "Bring a notebook", "Sports day for Class 5", "The school is closed on Monday", "ಶಾಲೆಗೆ ರಜೆ ಇದೆ", "స్కూల్ కి సెలవు", "स्कूल बंद रहेगा",
  ];
  it.each(REFUSED)("refuses: %s", (text) => { expect(mentionsMarks(text)).toBe(true); });
  it.each(ALLOWED)("allows: %s", (text) => { expect(mentionsMarks(text)).toBe(false); });
  it("braces are refused in any text, the link field too", () => {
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
  });
});
