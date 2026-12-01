/** The website's sample calls (C1's docs/contracts/website-voice-samples.md, 1 Dec 2026): what a checked entry of `public/samples/manifest.json` is. No server code here (the player imports it too). */
export const SAMPLE_LANGS = ["te", "en", "hi", "kn", "ta"] as const;
export type SampleCallLang = (typeof SAMPLE_LANGS)[number];
export const SAMPLE_LANG_NAMES: Record<SampleCallLang, string> = { te: "తెలుగు", en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ", ta: "தமிழ்" };
export type SampleSide = "assistant" | "customer";
export type SampleLine = { who: SampleSide; start: number; end: number; text: string };
export type SampleCall = { id: string; language: SampleCallLang; title: Partial<Record<string, string>> & { en: string }; src: string; seconds: number; lines: SampleLine[] };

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
