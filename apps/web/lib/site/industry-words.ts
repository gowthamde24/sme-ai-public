import translations from "./industry-pages.i18n.json";
import { INDUSTRY_PRICING_LINE, industryBySlug, type IndustryLang, type IndustryPageSpec } from "./industries";

/** A trade page's words in one language. SERVER ONLY: the translations are large (the proxy reads industries.ts, never this file). */
export type IndustryUi = { callTitle: string; callNote: string; caller: string; assistant: string; pricingLine: string };

export const INDUSTRY_UI_EN: IndustryUi = {
  callTitle: "An example of a call (calls are not on yet)",
  callNote: "Made up for this page, in English, to show how it will sound. The assistant will speak the caller\u2019s language.",
  caller: "Caller",
  assistant: "Assistant",
  pricingLine: INDUSTRY_PRICING_LINE,
};

type Translated = IndustryUi & { pages: Record<string, Omit<IndustryPageSpec, "slug" | "pack">> };
const TRANSLATED = translations as unknown as Record<Exclude<IndustryLang, "en">, Translated>;

export function industryIn(slug: string, lang: IndustryLang): { industry: IndustryPageSpec; ui: IndustryUi } | null {
  const industry = industryBySlug(slug);
  if (!industry) return null;
  if (lang === "en") return { industry, ui: INDUSTRY_UI_EN };
  const { pages, ...ui } = TRANSLATED[lang];
  return { industry: { ...industry, ...pages[slug] }, ui };
}
