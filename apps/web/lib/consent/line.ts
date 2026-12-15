import raw from "../../../../packages/contracts/consent_line.json";

import type { Lang } from "@/i18n/lang";

/**
 * The consent line a business puts next to the tick box of its own form (owner, 15 Dec 2026; C1's Release C): ONE source, packages/contracts/consent_line.json, for what the web
 * shows and the VERSION the API stores with each enquiry (so what the person saw is provable later). `{business}` becomes the business's own name. A language without its text is left out.
 */
export const CONSENT_VERSION: string = raw.version;
const TEXTS = raw.text as Partial<Record<Lang, string>>;
const LANGS: readonly Lang[] = ["en", "te", "hi", "kn"];

export function consentLines(business: string): { lang: Lang; text: string }[] {
  const name = business.trim() || "us";
  return LANGS.flatMap((lang) => (TEXTS[lang] ? [{ lang, text: TEXTS[lang]!.replaceAll(raw.placeholder, name) }] : []));
}
