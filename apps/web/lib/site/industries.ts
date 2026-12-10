import data from "./industry-pages.json";

/**
 * The industry pages (`/for/<industry>`, flag INDUSTRY_PAGES): one honest headline, three plain sections, a sample call and the pricing line. In English here; Telugu, Hindi and Kannada (`/te/for/<industry>`) in industry-words.ts.
 * The words and the business types live in industry-pages.json (data, not code); `pack` names the business type whose sample call the page shows (the app's `vc.cv.<pack>.friendly`, copied into `call`: the site never imports the app's dictionary).
 */
export type IndustryPageSpec = {
  slug: string;
  pack: string;
  label: string;
  headline: string;
  sub: string;
  sections: readonly { title: string; text: string }[];
  /** The made-up example call: four turns, the caller first (copied from the app's sample call of this business type: lib/site/industries.test.ts keeps the two in step). */
  call: readonly string[];
  metaTitle: string;
  metaDescription: string;
};

const DATA = data as unknown as { pricingLine: string; industries: readonly IndustryPageSpec[] };

export const INDUSTRY_PAGES: readonly IndustryPageSpec[] = DATA.industries;

/** The languages a trade page exists in (no Tamil). Kept here, small: the proxy reads this file. */
export const INDUSTRY_LANGS = ["en", "te", "hi", "kn"] as const;
export type IndustryLang = (typeof INDUSTRY_LANGS)[number];
export const isTranslatedIndustryLang = (v: string): v is Exclude<IndustryLang, "en"> => v !== "en" && (INDUSTRY_LANGS as readonly string[]).includes(v);
export const industryPath = (lang: IndustryLang, slug: string): string => (lang === "en" ? `/for/${slug}` : `/${lang}/for/${slug}`);
export const INDUSTRY_PRICING_LINE: string = DATA.pricingLine;

export function industryBySlug(slug: string): IndustryPageSpec | null {
  return INDUSTRY_PAGES.find((p) => p.slug === slug) ?? null;
}

/** The developer guide ("Send us a lead, get the call") is served at `/for/developers` beside the trade pages (its words: dev-guide.ts, large: the proxy and the home page read only this slug). */
export const DEV_GUIDE_SLUG = "developers";
export const isDevGuideSlug = (slug: string): boolean => slug === DEV_GUIDE_SLUG;
