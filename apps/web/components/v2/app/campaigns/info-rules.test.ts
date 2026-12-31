import { describe, expect, it } from "vitest";

import { INFO_MAX, linkInText, looksPersonal, readLink } from "./info-rules";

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

describe("a message that seems to name a child or marks", () => {
  it("warns on an amount, marks words, or a name from the list", () => {
    expect(looksPersonal("Fees of Rs 4500 are due")).toBe(true);
    expect(looksPersonal("Pay ₹4,500 by Friday")).toBe(true);
    expect(looksPersonal("Maths marks are out")).toBe(true);
    expect(looksPersonal("She got 82%")).toBe(true);
    expect(looksPersonal("Meena was absent", ["Meena"])).toBe(true);
  });
  it("does not warn on a plain notice, and ignores very short names", () => {
    expect(looksPersonal("School is closed on Monday for the holiday")).toBe(false);
    expect(looksPersonal("Bring a colour pencil box", ["Ai"])).toBe(false);
    expect(looksPersonal("Bring a notebook", ["Meena"])).toBe(false);
  });
});
