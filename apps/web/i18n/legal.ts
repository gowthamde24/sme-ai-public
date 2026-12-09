import legal from "@/i18n/strings/legal.json";

import { fill, type Vars } from "@/i18n/fill";
import type { SiteLang } from "@/i18n/lang";
import { dictFor, namedDict } from "@/i18n/strings";

/**
 * The words around the legal pages and the cookie notice (job BH): the summaries, the notice, the cookie settings, the footer links. The legal TEXTS themselves are in lib/legal/*-text*.ts;
 * the draft banner is English in every language (`humanOnly`).
 * SERVER ONLY, like landing.ts: a client component must not import this file (all four dictionaries would land in the browser); the server resolves the words a client island needs and passes them as props.
 */
export type LegalKey = keyof typeof legal;
export type LegalT = (key: LegalKey, vars?: Vars) => string;

const cache = new Map<string, Record<LegalKey, string>>();

export function legalDict(lang: SiteLang): Record<LegalKey, string> {
  return namedDict<Record<LegalKey, string>>(cache, lang, () => dictFor(legal as never, lang), legal as never);
}

export function legalT(lang: SiteLang): LegalT {
  const dict = legalDict(lang);
  return (key, vars) => fill(dict[key], vars);
}
