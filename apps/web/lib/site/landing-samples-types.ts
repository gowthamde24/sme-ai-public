import data from "./landing-samples-data.json";

/** The landing page's compact sample section (owner, 10 Dec 2026): ten different businesses per language, each a short scripted call. No server code here (the player imports it too). */
export const LANDING_LANGS = ["te", "hi", "en", "kn"] as const;
export type LandingLang = (typeof LANDING_LANGS)[number];
/** The language pills show each language in its own script. */
export const LANDING_LANG_NAMES: Record<LandingLang, string> = { te: "తెలుగు", hi: "हिन्दी", en: "English", kn: "ಕನ್ನಡ" };
export type LandingKind = keyof typeof data;
export const isLandingKind = (v: unknown): v is LandingKind => typeof v === "string" && Object.hasOwn(data, v);
/** The business type's label (English on every language: owner, 11 Dec 2026) and the one-line "what happens" in the sample's own language (lib/site/landing-samples-data.json). */
export const landingWords = (kind: LandingKind, lang: LandingLang): { type: string; what: string } => ({ type: data[kind].type[lang] ?? data[kind].type.en, what: data[kind].what[lang] }); // the card's label in the sample's own language, like its line (12 Dec 2026: no English label on a Telugu card)
export type LandingSample = { id: string; language: LandingLang; kind: LandingKind; slot: number; seconds: number; outbound: boolean; type: string; what: string };
export const clockOf = (seconds: number): string => {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
