import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { LANGS, type Lang } from "@/i18n/lang";

import { EXAMPLE_FIELDS, EXAMPLE_REVIEW, EXAMPLE_WORD, PLACED_FIELDS, exampleByLang, exampleFor, examplePacks, examplesFor, withExampleWord } from "./examples";
import data from "./examples.json";

const DATA = data as unknown as Record<string, unknown>;
/** any example word at the start, full or short, in any of the four languages */
const WORD_AT_START = /^(Example|ఉదాహరణ|ఉదా|उदाहरण|जैसे|ಉದಾಹರಣೆ|ಉದಾ)\s*:/u;
const WORD_ANYWHERE = /(Example|ఉదాహరణ|ఉదా|उदाहरण|जैसे|ಉದಾಹರಣೆ|ಉದಾ)\s*:/gu;
const packs = examplePacks();
const all = (fn: (pack: string | null, field: (typeof EXAMPLE_FIELDS)[number], lang: Lang) => void) => {
  for (const pack of [...packs, "default", null, "no_such_type"]) for (const field of EXAMPLE_FIELDS) for (const lang of LANGS) fn(pack, field, lang);
};

describe("the examples file (a copy of the planner's reports/examples-by-business-type.json)", () => {
  it("has a default entry with every field in every language, and the business types the brief names", () => {
    const def = DATA.default as Record<string, Record<string, string>>;
    for (const f of EXAMPLE_FIELDS) for (const l of LANGS) expect(def[f]?.[l], `default.${f}.${l}`).toBeTruthy();
    for (const p of ["textiles", "clinic", "coaching", "real_estate", "salon_beauty", "wholesale_b2b"]) expect(packs).toContain(p);
  });
  it("uses only the agreed field names (a new one has to be added to EXAMPLE_FIELDS first)", () => {
    for (const p of packs) for (const f of Object.keys(DATA[p] as object)) expect(EXAMPLE_FIELDS as readonly string[]).toContain(f);
  });
  it("marks te, hi and kn as not yet read by the owner (no behaviour difference)", () => {
    expect(EXAMPLE_REVIEW).toEqual({ en: "approved", te: "needs-review", hi: "needs-review", kn: "needs-review" });
  });
});

describe("exampleFor: pack -> default -> nothing, the example word once", () => {
  it("every field resolves for every business type, the default and an unknown type, in every language", () => {
    all((pack, field, lang) => expect(exampleFor(pack, field, lang), `${pack}.${field}.${lang}`).toBeTruthy());
  });
  it("every text starts with an example word and has it ONCE", () => {
    all((pack, field, lang) => {
      const text = exampleFor(pack, field, lang) ?? "";
      expect(text, `${pack}.${field}.${lang}`).toMatch(WORD_AT_START);
      expect(text.match(WORD_ANYWHERE), `${pack}.${field}.${lang}`).toHaveLength(1);
    });
  });
  it("no digit run that looks like a phone number, no Stack19, no stray braces", () => {
    all((pack, field, lang) => {
      const text = exampleFor(pack, field, lang) ?? "";
      expect(text, `${pack}.${field}.${lang}`).not.toMatch(/(?:\d[\s-]?){8,}/);
      expect(text.toLowerCase()).not.toContain("stack19");
      expect(text).not.toMatch(/[{}]/);
    });
  });
  it("a business type's own text wins; one it does not have, or an unknown type, gets the default's", () => {
    const def = (f: (typeof EXAMPLE_FIELDS)[number], l: Lang) => exampleFor("default", f, l);
    expect(exampleFor("textiles", "item_name", "en")).not.toBe(def("item_name", "en"));
    expect(exampleFor("no_such_type", "item_name", "en")).toBe(def("item_name", "en"));
    expect(exampleFor(null, "town", "te")).toBe(def("town", "te"));
    expect(exampleFor("_uses_default", "town", "en")).toBe(def("town", "en")); // a note in the file, never a type
  });
  it("a page's own fallback comes before the default, and gets the example word", () => {
    expect(exampleFor("no_such_type", "item_name", "en", { fallback: "Grey paver block" })).toBe("Example: Grey paver block");
    expect(exampleFor("textiles", "item_name", "en", { fallback: "Grey paver block" })).toBe(exampleFor("textiles", "item_name", "en"));
  });
  it("examplesFor and exampleByLang give only what was asked", () => {
    expect(Object.keys(examplesFor("clinic", ["shop_name", "town"], "hi"))).toEqual(["shop_name", "town"]);
    expect(Object.keys(exampleByLang("clinic", "greeting", LANGS))).toEqual([...LANGS]);
  });
  it("places only the fields the pages have boxes for", () => {
    expect(PLACED_FIELDS).toEqual(["shop_name", "town", "address", "item_name", "price_from", "price_to", "notes_what_we_sell", "never_promise", "faq_question", "faq_answer", "ask_customer", "greeting"]);
  });
});

describe("withExampleWord: the one place the word is added", () => {
  it("adds the language's word to a bare text, keeps a text that has one (any language, full or short), never twice", () => {
    expect(withExampleWord("What time do you open?", "en")).toBe("Example: What time do you open?");
    expect(withExampleWord("ఈరోజు ఎన్ని గంటలకు?", "te")).toBe(`${EXAMPLE_WORD.te} ఈరోజు ఎన్ని గంటలకు?`);
    for (const done of ["Example: 250", "example : 250", "ఉదా: 250", "ఉదాహరణ: 250", "जैसे: 250", "उदाहरण: 250", "ಉದಾ: 250", "ಉದಾಹರಣೆ: 250"]) expect(withExampleWord(done, "en")).toBe(done);
    expect(withExampleWord(withExampleWord("250", "kn"), "kn")).toBe(`${EXAMPLE_WORD.kn} 250`);
    expect(withExampleWord("  ", "en")).toBe("");
  });
});

describe("route size: the examples data never reaches a client component", () => {
  it("no client file imports lib/examples/examples (only the type file)", () => {
    const root = path.resolve(import.meta.dirname, "..", "..");
    const files = ["components/v2/app/settings/simple/BusinessSimple.tsx", "components/v2/app/settings/BusinessCardV6.tsx", "components/v2/app/assistant/AboutBusiness.tsx", "components/v2/app/assistant/TalkTraining.tsx", "components/v2/app/my-assistant/VoiceTone.tsx", "components/v2/app/my-assistant/GreetingBox.tsx", "components/v2/app/sell/SellWork.tsx", "components/v2/app/sell/SellSection.tsx", "components/v2/app/ExampleLine.tsx", "lib/examples/types.ts"];
    for (const f of files) {
      const src = readFileSync(path.join(root, f), "utf8");
      expect(src, f).not.toMatch(/from\s+["'][^"']*(lib\/examples\/examples|examples\.json)["']/);
    }
  });
});
