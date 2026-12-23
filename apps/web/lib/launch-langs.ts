/**
 * The four launch languages, in this order (owner, 13 Nov 2026): the ONE list every language menu starts from. No imports, so a page that only needs the list does not carry the assistant's language tables (route budget, 23 Dec).
 * `lib/languages.ts` re-exports it with the helpers that add the paused languages back when they are in use.
 */
export const LAUNCH_LANGS = ["en", "te", "hi", "kn"] as const;
export type LaunchLang = (typeof LAUNCH_LANGS)[number];
