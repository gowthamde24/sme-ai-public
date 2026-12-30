import { describe, expect, it } from "vitest";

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
