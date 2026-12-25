import { LANGS, type Lang } from "@/i18n/lang";

import data from "./never-ideas.json";

/**
 * Ready phrases to tap under "What must your assistant never say?" in the guided setup, by business type (gap 5 of reports/outpero-gaps-25dec.md). The SERVER half, like `examples.ts`: the page resolves the few phrases a shop needs
 * and passes them down as props, so the whole file never goes to the browser. The business types are DATA in `never-ideas.json` (groups of pack ids, like `examples.json`); this code names none, and asks the page for the id the registry (lib/packs) gave.
 *
 * Why short, two-word-or-more phrases in ONE language each: a saved phrase is a HARD block. Every line the assistant is about to speak is checked WORD FOR WORD against the list (`violates` in services/ai-api/app/talk_training/guard.py: case and
 * punctuation do not matter, the phrase must stand as whole words); a line that holds one is not spoken and a short "I will check with the team" is said instead. So a single common word ("free", "guarantee") would silence normal answers,
 * and a phrase written in English does not block the same promise said in Telugu letters. The page therefore offers the phrases in the shop's own calling languages, and the shop chooses which language to tap from.
 */
type Group = { packs: readonly string[]; ideas: Partial<Record<Lang, readonly string[]>> };
type File = { default: string; groups: Record<string, Group> };
const FILE = data as unknown as File;

/** te, hi and kn are drafts for a native reader (planner, 25 Dec 2026): a marker only, no behaviour difference (same as EXAMPLE_REVIEW). */
export const NEVER_IDEAS_REVIEW: Record<Lang, "approved" | "needs-review"> = { en: "approved", te: "needs-review", hi: "needs-review", kn: "needs-review" };

/** At most this many phrases are ever shown for one language (the brief: 4 to 6). */
export const NEVER_IDEAS_MAX = 6;

const groupOf = (packId: string | null | undefined): Group => {
  const own = packId ? Object.values(FILE.groups).find((g) => g.packs.includes(packId)) : undefined;
  return own ?? FILE.groups[FILE.default];
};

/** The phrases of one business type in one language; a language the group has none in gives []. A type in no group gets the default group's. */
export function neverIdeasFor(packId: string | null | undefined, lang: Lang): string[] {
  return (groupOf(packId).ideas[lang] ?? []).filter((p) => p.trim() !== "").slice(0, NEVER_IDEAS_MAX);
}

/**
 * The phrases for the languages the shop talks to its customers in, in the order given (the first is the one shown first). A language the file does not know is left out; with none left, the screen's own language (a shop
 * whose languages are not known is never shown another language's words); a language with no phrases is left out.
 */
export function neverIdeasByLang(packId: string | null | undefined, shopLangs: readonly string[], fallback: Lang): Partial<Record<Lang, string[]>> {
  const known = shopLangs.filter((l, i): l is Lang => (LANGS as readonly string[]).includes(l) && shopLangs.indexOf(l) === i);
  const out: Partial<Record<Lang, string[]>> = {};
  for (const l of known.length > 0 ? known : [fallback]) {
    const ideas = neverIdeasFor(packId, l);
    if (ideas.length > 0) out[l] = ideas;
  }
  return out;
}

/** The pack ids the file names (for the tests: every business type must be in a group or knowingly get the default). */
export const neverIdeaPacks = (): string[] => Object.values(FILE.groups).flatMap((g) => [...g.packs]);
