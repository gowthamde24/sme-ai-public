import { afterEach, describe, expect, it } from "vitest";

import app from "@/i18n/strings/app.json";
import { DEFAULT_ASSISTANT_NAME, setAssistantNameProvider } from "@/lib/assistant/name";

import { frameLabels } from "@/i18n/app";
import { appDict } from "@/i18n/app";
import { forgetWordsFor, wordsFor } from "@/i18n/app-words";

describe("wordsFor and frameLabels are made once and handed out as copies (job fast-taps: each call walked the whole dictionary)", () => {
  it("gives the same words as filtering the dictionary by the prefixes and the extra keys", () => {
    forgetWordsFor();
    const dict = appDict("en") as Record<string, string>;
    const expected = Object.fromEntries(Object.entries(dict).filter(([k]) => k.startsWith("chats6.photos.") || k === "nav.item.m-today"));
    expect(wordsFor("en", ["chats6.photos."], ["nav.item.m-today"])).toEqual(expected);
    expect(Object.keys(expected).length).toBeGreaterThan(5);
  });
  it("is the same answer the second time, but never the same object: a caller may add to its words", () => {
    const a = wordsFor("en", ["chats6.ready."]);
    a.extra = "x";
    const b = wordsFor("en", ["chats6.ready."]);
    expect(b.extra).toBeUndefined();
    expect(b).not.toBe(a);
    expect(Object.keys(b).length).toBeGreaterThan(3);
  });
  it("another language or another prefix is another answer", () => {
    expect(wordsFor("te", ["chats6.ready."])["chats6.ready.send"]).not.toBe(wordsFor("en", ["chats6.ready."])["chats6.ready.send"]);
    expect(Object.keys(wordsFor("en", ["chats6.ready."]))).not.toEqual(Object.keys(wordsFor("en", ["chats6.photos."])));
  });
  it("frameLabels: the frame's words, a copy each time", () => {
    const a = frameLabels("en");
    expect(Object.keys(a).every((k) => /^(frame|nav|notify|robust|problem|notfound|pwa)\./.test(k))).toBe(true);
    a.zzz = "x";
    expect(frameLabels("en").zzz).toBeUndefined();
  });
  it("holds a bounded number of sets: a flood of different prefixes cannot grow it without end, and the answers stay right", () => {
    forgetWordsFor();
    for (let i = 0; i < 700; i++) wordsFor("en", [`no.such.prefix.${i}.`]);
    expect(Object.keys(wordsFor("en", ["chats6.ready."])).length).toBeGreaterThan(3);
  });
});

describe("one business's assistant name never reaches another (review of 1 Jan 2027: the sets were kept per language, and the dictionary is built per language AND assistant name)", () => {
  afterEach(() => {
    setAssistantNameProvider(() => DEFAULT_ASSISTANT_NAME);
    forgetWordsFor();
  });
  const raw = app as unknown as Record<string, { en: string }>;
  const WORDS_KEY = Object.keys(raw).find((k) => k.startsWith("today.") && raw[k].en.includes("{assistant}"))!;
  const FRAME_KEY = Object.keys(raw).find((k) => /^(frame|nav|notify|robust)\./.test(k) && raw[k].en.includes("{assistant}"))!;
  const as = (name: string) => setAssistantNameProvider(() => name);

  it("the keys of the test exist", () => {
    expect(WORDS_KEY).toBeTruthy();
    expect(FRAME_KEY).toBeTruthy();
  });
  it("wordsFor: Asha, then Ravi: Ravi and no Asha; then the default name", () => {
    forgetWordsFor();
    as("Asha");
    expect(wordsFor("en", [WORDS_KEY])[WORDS_KEY]).toContain("Asha");
    as("Ravi");
    const ravi = wordsFor("en", [WORDS_KEY])[WORDS_KEY];
    expect(ravi).toContain("Ravi");
    expect(ravi).not.toContain("Asha");
    as(DEFAULT_ASSISTANT_NAME);
    expect(wordsFor("en", [WORDS_KEY])[WORDS_KEY]).not.toMatch(/Asha|Ravi/);
  });
  it("frameLabels: the same", () => {
    as("Asha");
    expect(frameLabels("en")[FRAME_KEY]).toContain("Asha");
    as("Ravi");
    const ravi = frameLabels("en")[FRAME_KEY];
    expect(ravi).toContain("Ravi");
    expect(ravi).not.toContain("Asha");
    as(DEFAULT_ASSISTANT_NAME);
    expect(frameLabels("en")[FRAME_KEY]).not.toMatch(/Asha|Ravi/);
  });
  it("two requests with different names, interleaved: each gets its own, every time", () => {
    for (let i = 0; i < 6; i++) {
      const name = i % 2 === 0 ? "Asha" : "Ravi";
      const other = i % 2 === 0 ? "Ravi" : "Asha";
      as(name);
      const w = wordsFor("en", [WORDS_KEY])[WORDS_KEY];
      const f = frameLabels("en")[FRAME_KEY];
      expect(w).toContain(name);
      expect(w).not.toContain(other);
      expect(f).toContain(name);
      expect(f).not.toContain(other);
    }
  });
});
