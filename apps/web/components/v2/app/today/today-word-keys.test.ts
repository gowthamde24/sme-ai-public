import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

import { TODAY_WORD_KEYS } from "./today-word-keys";

const DIR = path.join(process.cwd(), "components/v2/app/today");
const APP = path.join(process.cwd(), "components/v2/app");
/** The cards' own file, the done list, and every file of ours the cards draw with the same words. */
function files(): string[] {
  const seen = new Set<string>();
  const add = (file: string) => {
    if (seen.has(file)) return;
    seen.add(file);
    const text = fs.readFileSync(file, "utf8");
    for (const m of text.matchAll(/(?:from|import\()\s*"(\.{1,2}\/[^"]+|@\/components\/v2\/app\/[^"]+)"/g)) {
      const base = m[1]!.startsWith("@/") ? path.join(process.cwd(), m[1]!.slice(2)) : path.resolve(path.dirname(file), m[1]!);
      const hit = [`${base}.tsx`, `${base}.ts`].find((f) => fs.existsSync(f));
      if (hit && hit.startsWith(APP) && !hit.endsWith("today-word-keys.ts")) add(hit);
    }
  };
  for (const f of ["NeedsYou.tsx", "DoneSection.tsx"]) add(path.join(DIR, f));
  return [...seen];
}

describe("the words the Today cards load", () => {
  // 21 Dec 2026: a promised call-back showed "today.title.owed" on the page: the words existed, but the list of words the page loads did not name them
  it("every word a card asks for by name is loaded, with its short-row form, and exists in all four languages", () => {
    const loaded = new Set<string>(TODAY_WORD_KEYS);
    const asked = new Set<string>();
    for (const file of files()) {
      const text = fs.readFileSync(file, "utf8");
      for (const m of text.matchAll(/say\(words,\s*"([a-z][\w.]+)"/g)) asked.add(m[1]!);
      if (!file.endsWith("NeedsYou.tsx")) continue;
      for (const m of text.matchAll(/"(today\.[a-z][\w.]*\w)"/g)) asked.add(m[1]!);
      // built in the code as `${key}.row`: a card's kind, its step and its badge
      for (const m of text.matchAll(/(?:\b(?:kind|step|key): |\? |: )"(today\.(?:kind|step|badge)\.[a-z]+)"/g)) asked.add(`${m[1]!}.row`);
    }
    expect(asked.size).toBeGreaterThan(80);
    expect([...asked].filter((k) => !loaded.has(k)).sort()).toEqual([]);
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(lang) as Record<string, string>;
      expect(TODAY_WORD_KEYS.filter((k) => !d[k]), lang).toEqual([]);
    }
  });
});
