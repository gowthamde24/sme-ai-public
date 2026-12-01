import { afterEach, describe, expect, it, vi } from "vitest";

import app from "./app.json";
import { dictFor, namedDict, reviewedOnly } from "./index";

const DATA = {
  "a.one": { en: "Today", te: "ఈరోజు", hi: "आज", kn: "ಇಂದು", status: { te: "reviewed", hi: "draft", kn: "draft" } },
  "a.two": { en: "Needs you", te: "మీరు చూడాలి", hi: "आपको देखना है", kn: "ನೀವು ನೋಡಬೇಕು", status: { te: "draft", hi: "reviewed", kn: "draft" } },
} as const;

afterEach(() => vi.unstubAllEnvs());

describe("reviewed-only mode (Customer Zero: REVIEWED_TRANSLATIONS_ONLY=1)", () => {
  it("is off unless the flag is exactly 1", () => {
    expect(reviewedOnly()).toBe(false);
    vi.stubEnv("REVIEWED_TRANSLATIONS_ONLY", "true");
    expect(reviewedOnly()).toBe(false);
    vi.stubEnv("REVIEWED_TRANSLATIONS_ONLY", "1");
    expect(reviewedOnly()).toBe(true);
  });
  it("off: the drafts show in every language", () => {
    expect(dictFor(DATA, "te")["a.two"]).toBe("మీరు చూడాలి");
    expect(dictFor(DATA, "hi")["a.one"]).toBe("आज");
  });
  it("on: only the strings reviewed in THAT language show it; every other string shows its English", () => {
    vi.stubEnv("REVIEWED_TRANSLATIONS_ONLY", "1");
    expect(dictFor(DATA, "te")).toEqual({ "a.one": "ఈరోజు", "a.two": "Needs you" });
    expect(dictFor(DATA, "hi")).toEqual({ "a.one": "Today", "a.two": "आपको देखना है" });
    expect(dictFor(DATA, "kn")).toEqual({ "a.one": "Today", "a.two": "Needs you" });
    expect(dictFor(DATA, "en")).toEqual({ "a.one": "Today", "a.two": "Needs you" });
  });
  it("on: the real app store never shows an empty string or a bare key in any language, and Telugu shows only what is reviewed", () => {
    vi.stubEnv("REVIEWED_TRANSLATIONS_ONLY", "1");
    for (const lang of ["te", "hi", "kn"] as const) {
      const dict = dictFor(app as never, lang) as Record<string, string>;
      for (const [k, v] of Object.entries(dict)) {
        expect(v.trim().length, `${lang}:${k}`).toBeGreaterThan(0);
        expect(v, `${lang}:${k} is the key`).not.toBe(k);
        const reviewed = (app as Record<string, { status: Record<string, string> }>)[k].status[lang] === "reviewed";
        if (!reviewed) expect(v, `${lang}:${k} is English until reviewed`).toBe((app as Record<string, { en: string }>)[k].en);
      }
    }
  }, 60_000);
});

describe("reviewed-only mode and the default assistant name", () => {
  const NAMED = {
    "n.en": { en: "{assistant} proposed a visit", te: "{assistant} విజిట్ సూచించింది", hi: "x", kn: "x", status: { te: "draft", hi: "draft", kn: "draft" } },
    "n.te": { en: "{assistant} is on", te: "{assistant} ఆన్‌లో ఉంది", hi: "x", kn: "x", status: { te: "reviewed", hi: "draft", kn: "draft" } },
  } as const;
  const build = (lang: "te") => namedDict<Record<string, string>>(new Map(), lang, () => dictFor(NAMED as never, lang) as Record<string, string>, NAMED as never);
  it("on: an English fallback keeps the English default name (no Telugu word inside an English sentence); a reviewed Telugu string gets the Telugu one", () => {
    vi.stubEnv("REVIEWED_TRANSLATIONS_ONLY", "1");
    expect(build("te")).toEqual({ "n.en": "Your assistant proposed a visit", "n.te": "మీ అసిస్టెంట్ ఆన్‌లో ఉంది" });
  });
  it("off: the drafts get the Telugu name as before", () => {
    expect(build("te")["n.en"]).toBe("మీ అసిస్టెంట్ విజిట్ సూచించింది");
  });
});

describe("a changed line nobody has read shows the English until someone has (until_read, 1 Dec 2026)", () => {
  const held = { "h.one": { en: "A phone assistant.", te: "ఫోన్ అసిస్టెంట్.", hi: "फ़ोन असिस्टेंट।", kn: "ಫೋನ್ ಅಸಿಸ್ಟೆಂಟ್.", ta: "தொலைபேசி", status: { te: "draft", hi: "reviewed", kn: "draft", ta: "draft" }, until_read: true }, "h.two": { en: "Today", te: "ఈరోజు", hi: "आज", kn: "ಇಂದು", status: { te: "draft", hi: "draft", kn: "draft" } } };
  it("with the switch off: Telugu and Kannada show the English; a language that has been read shows its words; every other line is as before", () => {
    expect(dictFor(held, "te")).toEqual({ "h.one": "A phone assistant.", "h.two": "ఈరోజు" });
    expect(dictFor(held, "kn")).toEqual({ "h.one": "A phone assistant.", "h.two": "ಇಂದು" });
    expect(dictFor(held, "hi")).toEqual({ "h.one": "फ़ोन असिस्टेंट।", "h.two": "आज" });
    expect(dictFor(held, "en")).toEqual({ "h.one": "A phone assistant.", "h.two": "Today" });
    expect(dictFor(held, "ta")["h.one"]).toBe("தொலைபேசி"); // Tamil is not part of this hold
  });
});

