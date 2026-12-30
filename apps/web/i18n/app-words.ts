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

// A screen asks for the same prefixes on every request, and each ask walked the whole dictionary (about 25,000 keys, once per call, many calls per page): the single biggest named cost of a Today render in the CPU profile of 31 Dec 2026 (job fast-taps). The dictionaries never change while the server
// runs, so the answer for (language, prefixes, extra keys) is made once and every caller gets its own shallow copy (a caller may add to its words).
const memo = new Map<string, Record<string, string>>();
const MAX_MEMO = 300;

export function wordsFor(lang: Lang, prefixes: readonly string[], extra: readonly string[] = []): Record<string, string> {
  const key = `${lang}\u0000${prefixes.join("\u0001")}\u0000${extra.join("\u0001")}`;
  let hit = memo.get(key);
  if (!hit) {
    if (memo.size >= MAX_MEMO) memo.clear(); // (the callers ask a few dozen different sets; a bug that makes up keys cannot grow it without end)
    const dict = appDict(lang) as Record<string, string>;
    const wanted = new Set(extra);
    hit = Object.fromEntries(Object.entries(dict).filter(([k]) => wanted.has(k) || prefixes.some((p) => k.startsWith(p))));
    memo.set(key, hit);
  }
  return { ...hit };
}

/** For a test that changes a dictionary under the cache. */
export function forgetWordsFor(): void {
  memo.clear();
}
