import liveLanguages from "./live-languages.json";
import sampleCards from "./sample-cards.json";
import sampleTypes from "./sample-types.json";

/** The website's sample calls (C1's docs/contracts/website-voice-samples.md, 1 Dec 2026): what a checked entry of `public/samples/manifest.json` is. No server code here (the player imports it too). */
export const SAMPLE_LANGS = ["te", "en", "hi", "kn", "ta", "ml", "mr"] as const;
export type SampleCallLang = (typeof SAMPLE_LANGS)[number];
export const SAMPLE_LANG_NAMES: Record<SampleCallLang, string> = { te: "తెలుగు", en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ", ta: "தமிழ்", ml: "മലയാളം", mr: "मराठी" };
/** Does the product serve this language for REAL calls? `live` only for a language in lib/site/live-languages.json (a person changes that file when the product ships a language); every other language is `coming_soon`, whatever a manifest says, so a wrong word in a manifest can never claim a language the product does not serve. */
export type SampleSupport = "live" | "coming_soon";
export const supportOf = (language: string, declared: unknown): SampleSupport => ((liveLanguages.live as readonly string[]).includes(language) && declared !== "coming_soon" ? "live" : "coming_soon");
export type SampleSide = "assistant" | "customer";
export type SampleLine = { who: SampleSide; start: number; end: number; text: string };
/** Which way the call went. Outgoing calls (the assistant calling leads) are not available yet: they are shown apart, as "coming soon". A manifest without `direction` means incoming. */
export type SampleDirection = "incoming" | "outgoing";
/** The two voices' names (manifest `voices`), when it gives them. */
/** `tuned`: the voice is one of the ten Stack19 has tuned by ear for phone calls (the manifest says so; absent = not tuned, so nothing is claimed). */
export type SampleVoices = { assistant: string | null; customer: string | null; tuned: { assistant: boolean; customer: boolean } };
export type SampleCall = { id: string; language: SampleCallLang; /** live, or coming_soon (a language not offered for real calls yet: the card says Draft) */ support: SampleSupport; title: Partial<Record<string, string>> & { en: string }; src: string; seconds: number; lines: SampleLine[]; direction: SampleDirection; /** a pack's business type (a closed word), when the manifest gives one the website has a word for */ type: SampleType | null; voices: SampleVoices };
/** The kinds of sample the website has its own title for, used when the manifest gives none: kind -> the title's string key (sample-cards.json, data). */
export const SAMPLE_CARD_TITLES = sampleCards;
export type SampleCard = keyof typeof sampleCards;
/** The business types the website has a filter word for: type id -> the word's string key (sample-types.json, data). A type outside it is still shown, without a filter chip. */
export const SAMPLE_TYPE_WORDS = sampleTypes;
export type SampleType = keyof typeof sampleTypes;
export const isSampleType = (v: unknown): v is SampleType => typeof v === "string" && Object.hasOwn(sampleTypes, v);
export const isSampleCard = (v: unknown): v is SampleCard => typeof v === "string" && Object.hasOwn(sampleCards, v);
/** A checked entry as the manifest has it: its title may still be missing when its kind is one we can name. */
export type SampleEntry = Omit<SampleCall, "title"> & { title: Partial<Record<string, string>>; card: SampleCard | null };

export const clock = (seconds: number): string => {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
/** The lines being said at a moment (two may overlap); between lines, the last one said. */
export function linesAt(lines: readonly SampleLine[], at: number): number[] {
  const now = lines.map((l, i) => (at >= l.start && at < l.end ? i : -1)).filter((i) => i >= 0);
  if (now.length > 0) return now;
  const said = lines.reduce((last, l, i) => (l.start <= at ? i : last), -1);
  return said < 0 ? [] : [said];
}
