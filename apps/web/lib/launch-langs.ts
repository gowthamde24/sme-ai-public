/**
 * The four launch languages, in this order (owner, 13 Nov 2026): the ONE list every language menu starts from. No imports, so a page that only needs the list does not carry the assistant's language tables (route budget, 23 Dec).
 * `lib/languages.ts` re-exports it with the helpers that add the paused languages back when they are in use.
 */
export const LAUNCH_LANGS = ["en", "te", "hi", "kn"] as const;
export type LaunchLang = (typeof LAUNCH_LANGS)[number];

/** A menu's choices: the four launch languages, then any of `all` a person already saved (so the next Save never drops it), in `all`'s order. */
export function shownWithSaved<T extends string>(all: readonly T[], saved: readonly (string | null | undefined)[]): T[] {
  return all.filter((l) => (LAUNCH_LANGS as readonly string[]).includes(l) || saved.includes(l));
}
