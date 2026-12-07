import { describe, expect, it } from "vitest";

import { SITE_LANGS_SHOWN, shownLangs } from "./site-lang";

describe("the languages a visitor is offered (owner, 5 Dec 2026: Tamil later; no Malayalam or Marathi pages exist)", () => {
  it("lists only en, te, hi and kn", () => {
    expect([...SITE_LANGS_SHOWN]).toEqual(["en", "te", "hi", "kn"]);
    expect(shownLangs("te")).toEqual(["en", "te", "hi", "kn"]);
  });
  it("a visitor who has a Tamil link still sees their own language in the switcher", () => {
    expect(shownLangs("ta")).toEqual(["en", "te", "hi", "kn", "ta"]);
  });
});
