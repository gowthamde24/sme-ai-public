import english from "./industry-pages.json";
import translations from "./industry-pages.i18n.json";
import { INDUSTRY_PRICING_LINE, industryBySlug, type IndustryLang, type IndustryPageSpec } from "./industries";
import { launchedText } from "./launch-words";

/** A trade page's words in one language. SERVER ONLY: the translations are large (the proxy reads industries.ts, never this file). */
export type IndustryUi = { callTitle: string; callNote: string; caller: string; assistant: string; pricingLine: string };

export const INDUSTRY_UI_EN: IndustryUi = {
  callTitle: "An example of a call (calls are not on yet)",
  callNote: "Made up for this page, in English, to show how it will sound. The assistant will speak the caller\u2019s language.",
  caller: "Caller",
  assistant: "Assistant",
  pricingLine: INDUSTRY_PRICING_LINE,
};

/** The after-launch words of the example-call heading, its note and the pricing line (M3, 16 Dec 2026): no "calls are not on yet", no "free during early access". */
type PostUi = Pick<IndustryUi, "callTitle" | "callNote" | "pricingLine">;
type Translated = IndustryUi & { post: PostUi; pages: Record<string, Omit<IndustryPageSpec, "slug" | "pack">> };
const TRANSLATED = translations as unknown as Record<Exclude<IndustryLang, "en">, Translated>;
const POST_EN = (english as unknown as { post: PostUi }).post;

/** A trade page's words; `launched` (the LAUNCH switch is open): the after-launch words, and the title and description without "(opening soon)" and "Being set up:". */
export function industryIn(slug: string, lang: IndustryLang, launched = false): { industry: IndustryPageSpec; ui: IndustryUi } | null {
  const found = industryBySlug(slug);
  if (!found) return null;
  let industry = found;
  let ui = INDUSTRY_UI_EN;
  if (lang !== "en") {
    const tr = TRANSLATED[lang];
    industry = { ...found, ...tr.pages[slug] };
    ui = { callTitle: tr.callTitle, callNote: tr.callNote, caller: tr.caller, assistant: tr.assistant, pricingLine: tr.pricingLine };
  }
  if (!launched) return { industry, ui };
  const post = lang === "en" ? POST_EN : TRANSLATED[lang].post;
  return { industry: { ...industry, headline: launchedText(industry.headline), sub: launchedText(industry.sub), sections: industry.sections.map((x) => ({ ...x, title: launchedText(x.title), text: launchedText(x.text) })), metaTitle: launchedText(industry.metaTitle), metaDescription: launchedText(industry.metaDescription) }, ui: { ...ui, ...post } };
}
