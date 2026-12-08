import held from "./held-pack-words.json";
import { fillPlain } from "@/i18n/fill";
import type { SiteLang } from "@/i18n/lang";
import { withNamedAssistant } from "@/lib/assistant/default-name";
import { DEFAULT_ASSISTANT_NAME } from "@/lib/assistant/name";

import bundle from "./site-packs.generated.json";
import type { OwlId, SitePack, Text } from "./types";

const HELD: ReadonlySet<string> = new Set(held.english);

/**
 * The business types that have a public page (job CM): read from the generated bundle, which `make site-packs` builds from the pack files (pack.json + landing.json). SERVER ONLY (it holds four languages of
 * every page; a test keeps it out of client components). No business type is named here or anywhere in the site's code: the pages, the home page's cards and the sitemap come from this list, so a new landing.json is
 * a new page with no code.
 */
const DATA = bundle as unknown as { packs: readonly SitePack[] };

export const SITE_PACKS: readonly SitePack[] = DATA.packs;

export function packBySlug(slug: string): SitePack | null {
  return SITE_PACKS.find((p) => p.slug === slug) ?? null;
}

/** A text in one language, English when the language has none. */
export function textIn(text: Text | undefined, lang: SiteLang): string {
  if (!text) return "";
  if (lang === "en" || HELD.has(text.en)) return text.en; // (held: a changed line nobody has read yet, held-pack-words.json)
  return text[lang] || text.en;
}

/** `textIn` with {brand} and {assistant} filled for running text in a page. The public site names no assistant: it is the default phrase in the language of the words shown (an English line stays English), capitalised at a sentence start. */
export const say = (text: Text | undefined, lang: SiteLang): string => {
  const words = textIn(text, lang);
  return fillPlain(withNamedAssistant(words, DEFAULT_ASSISTANT_NAME, words === text?.en ? "en" : lang));
};

/** The owl's name in this business type's own words (Fee Desk, Site Measurer), English when the pack has none. */
export function owlName(pack: SitePack, owl: OwlId, lang: SiteLang): string | null {
  const t = pack.agents[owl];
  return t ? textIn(t, lang) : null;
}
