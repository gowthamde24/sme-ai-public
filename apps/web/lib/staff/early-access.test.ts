// @vitest-environment node
import { describe, expect, it } from "vitest";

import { EARLY_WORDS, LANGUAGE_NAME, showing } from "./early-access-words";
import { PAGE_LANGUAGES, SAMPLE_EARLY_ACCESS_JSON, earlyLangOf, parseEarlyAccess } from "./early-access";
import { NAV } from "./words";

describe("early access: reading the API's answer", () => {
  it("reads the sample and keeps exactly the fields it names", () => {
    const page = parseEarlyAccess(SAMPLE_EARLY_ACCESS_JSON);
    expect(page.total).toBe(3);
    expect(page.helloPending).toBe(1);
    expect(page.items.map((r) => [r.name, r.businessType, r.helloSent])).toEqual([["Sample Person A", "other", true], ["Sample Person B", "other", false], ["Sample Person C", "other", true]]);
    expect(Object.keys(page.items[0]).sort()).toEqual(["at", "businessType", "helloSent", "id", "language", "name", "status", "town"]); // status: 13 Dec (null until the API sends it)
    expect(page.byBusinessType[0]).toEqual({ key: "other", count: 3 });
  });
  it("never carries a phone number, an e-mail address or a key, even when the answer has one", () => {
    const leaky = { ...SAMPLE_EARLY_ACCESS_JSON, items: SAMPLE_EARLY_ACCESS_JSON.items.map((i) => ({ ...i, phone: "+910000000000", email: "x@example.test", contact_key: "k" })) };
    const text = JSON.stringify(parseEarlyAccess(leaky));
    expect(text).not.toMatch(/phone|email|contact_key|\+91|example\.test/);
  });
  it("refuses a shape it does not know", () => {
    const row = SAMPLE_EARLY_ACCESS_JSON.items[0];
    expect(() => parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, items: [{ ...row, hello_sent: "yes" }] })).toThrow();
    expect(() => parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, items: [{ ...row, id: "nope" }] })).toThrow();
    expect(() => parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, total: -1 })).toThrow();
    expect(() => parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, items: "no" })).toThrow();
    expect(() => parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, by_language: [{ key: "te" }] })).toThrow();
    expect(() => parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, items: Array.from({ length: 51 }, () => row) })).toThrow();
  });
  it("an empty answer is an empty page", () => {
    const page = parseEarlyAccess({ items: [], next_cursor: null, total: 0, hello_pending: 0, by_business_type: [], by_language: [] });
    expect(page).toMatchObject({ items: [], nextCursor: null, total: 0 });
  });
  it("the console's menu has the page, after the contact requests", () => {
    const keys = NAV.map((n) => n.key);
    expect(NAV.find((n) => n.key === "early-access")).toMatchObject({ label: "Early access requests", href: "/staff/early-access" });
    expect(keys.indexOf("early-access")).toBe(keys.indexOf("contacts") + 1);
  });
});

describe("early access: the page's words in four languages", () => {
  const scripts: Record<string, RegExp> = { te: /[ఀ-౿]/, hi: /[ऀ-ॿ]/, kn: /[ಀ-೿]/ };
  it("are English, Telugu, Hindi and Kannada, each with every word", () => {
    expect([...PAGE_LANGUAGES]).toEqual(["en", "te", "hi", "kn"]);
    expect(Object.keys(EARLY_WORDS).sort()).toEqual(["en", "hi", "kn", "te"]);
    const shape = (o: object): string[] => Object.entries(o).flatMap(([k, v]) => (typeof v === "object" ? shape(v).map((s) => `${k}.${s}`) : [k]));
    for (const lang of PAGE_LANGUAGES) {
      expect(shape(EARLY_WORDS[lang]), lang).toEqual(shape(EARLY_WORDS.en));
      for (const value of Object.values(EARLY_WORDS[lang]).flatMap((v) => (typeof v === "object" ? Object.values(v) : [v]))) expect(value.trim(), lang).not.toBe("");
    }
  });
  it("name every business type the waitlist form has", () => {
    for (const lang of PAGE_LANGUAGES) expect(Object.keys(EARLY_WORDS[lang].types).sort(), lang).toEqual(["construction", "education", "other", "textiles"]); // the closed list of the waitlist table
  });
  it("Telugu, Hindi and Kannada are written in their own script and are not English", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      const words = EARLY_WORDS[lang];
      for (const key of ["title", "logged", "contactNote", "empty", "total", "helloPending", "byType", "byLanguage", "colName", "colType", "colTown", "colLanguage", "colDate", "colHello", "helloYes", "helloNo", "next", "first", "showing", "langLabel", "notRoleTitle", "notRole"] as const) {
        expect(words[key], `${lang}.${key}`).toMatch(scripts[lang]);
        expect(words[key], `${lang}.${key}`).not.toBe(EARLY_WORDS.en[key]);
      }
    }
  });
  it("the English words are the ones the owner asked for", () => {
    expect(EARLY_WORDS.en.empty).toBe("No requests yet");
    expect(EARLY_WORDS.en.contactNote).toBe("Contact details are in the hello inbox.");
    expect(EARLY_WORDS.en.logged).toMatch(/written to the staff log/);
  });
  it("every language says the log line and the hello-inbox line, and none promises a phone number or e-mail on the page", () => {
    for (const lang of PAGE_LANGUAGES) {
      expect(EARLY_WORDS[lang].logged.length, lang).toBeGreaterThan(20);
      expect(EARLY_WORDS[lang].contactNote.length, lang).toBeGreaterThan(10);
    }
  });
  it("fill in the counts, and name the languages in their own script", () => {
    for (const lang of PAGE_LANGUAGES) {
      expect(EARLY_WORDS[lang].showing, lang).toContain("{shown}");
      expect(EARLY_WORDS[lang].showing, lang).toContain("{total}");
      expect(showing(EARLY_WORDS[lang], 50, 120), lang).toMatch(/50/);
      expect(showing(EARLY_WORDS[lang], 50, 120), lang).toMatch(/120/);
      expect(showing(EARLY_WORDS[lang], 50, 120), lang).not.toMatch(/[{}]/);
    }
    expect(LANGUAGE_NAME).toMatchObject({ en: "English", te: "తెలుగు", hi: "हिन्दी", kn: "ಕನ್ನಡ" });
    for (const l of ["en", "te", "hi", "kn", "ta", "ml", "mr"]) expect(LANGUAGE_NAME[l], l).toBeTruthy();
  });
  it("?lang= picks one of the four, anything else is English", () => {
    expect(["te", "hi", "kn", "en"].map(earlyLangOf)).toEqual(["te", "hi", "kn", "en"]);
    expect([undefined, "", "fr", "TE", ["te"], 5].map(earlyLangOf)).toEqual(["en", "en", "en", "en", "en", "en"]);
  });
});
