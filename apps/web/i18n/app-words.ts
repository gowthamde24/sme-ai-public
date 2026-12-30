import { appDict } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import type { Lang } from "@/i18n/lang";

/**
 * The words one screen needs, in the person's language (job BK): every app string whose key starts with one of `prefixes`, plus the exact `extra` keys. SERVER ONLY (it reads the dictionaries): the page
 * calls it and hands the result to its parts as `words`, so a browser never receives a language it is not using nor strings it does not draw.
 */
/** The words of the shared parts (the "could not load" page) in the language of the person asking: for a page that stops early, before it has read its own words. */
export async function partsWords(): Promise<Record<string, string>> {
  return wordsFor(await getLang(), ["parts."]);
}

// A screen asks for the same prefixes on every request, and each ask walked the whole dictionary (about 25,000 keys, once per call, many calls per page): the single biggest named cost of a Today render in the CPU profile of 31 Dec 2026 (job fast-taps).
// The sets are kept PER DICTIONARY OBJECT, never per language: appDict(lang) is built per language AND per assistant name (every {assistant} in it is already the chosen name of the workspace being drawn, i18n/strings/index.ts namedDict), so a key made of the language alone
// would show the first business's assistant name to every other business on the instance (review of 1 Jan 2027). A dictionary the store drops is dropped with its sets (WeakMap). Every caller gets its own shallow copy (a caller may add to its words).
let memo = new WeakMap<object, Map<string, Record<string, string>>>();
const MAX_SETS = 300; // per dictionary

export function wordsFor(lang: Lang, prefixes: readonly string[], extra: readonly string[] = []): Record<string, string> {
  const dict = appDict(lang) as Record<string, string>;
  let sets = memo.get(dict);
  if (!sets) memo.set(dict, (sets = new Map()));
  const key = `${prefixes.join("\u0001")}\u0000${extra.join("\u0001")}`;
  let hit = sets.get(key);
  if (!hit) {
    if (sets.size >= MAX_SETS) sets.clear(); // (the callers ask a few dozen different sets; a bug that makes up keys cannot grow it without end)
    const wanted = new Set(extra);
    hit = Object.fromEntries(Object.entries(dict).filter(([k]) => wanted.has(k) || prefixes.some((p) => k.startsWith(p))));
    sets.set(key, hit);
  }
  return { ...hit };
}

/** For a test that changes a dictionary under the cache. */
export function forgetWordsFor(): void {
  memo = new WeakMap();
}
