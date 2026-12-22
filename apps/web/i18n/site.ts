import site from "@/i18n/strings/site.json";

import { fill, type Vars } from "@/i18n/fill";
import { DEFAULT_NAME_BY_LANG, withNamedAssistant } from "@/lib/assistant/default-name";
import { DEFAULT_ASSISTANT_NAME } from "@/lib/assistant/name";
import type { SiteLang } from "@/i18n/lang";
import { dictFor, namedDict } from "@/i18n/strings";
import { claimAfterLaunch, claimBeforeLaunch } from "@/lib/site/launch-words";

/**
 * The public website's words for one language (job CM): the home page, pricing, how it works, security, contact, help and the calculator. SERVER ONLY, like landing.ts: all four dictionaries would land in the browser
 * bundle if a client component imported this file, so the server passes the few strings a client island needs as props (a test enforces it). The words of each business type's own page are in packages/packs
 * (landing.json), not here.
 */
export type SiteKey = keyof typeof site;
export type SiteDict = Record<SiteKey, string>;
export type SiteT = (key: SiteKey, vars?: Vars) => string;

const cache = new Map<string, SiteDict>();

/** The public site names no assistant (owner, 28 Oct): wherever its words say `{assistant}` the visitor reads "your assistant" in their language (lib/assistant/name.ts), whatever name a workspace has chosen. */
export const SITE_ASSISTANT = DEFAULT_NAME_BY_LANG;
export const withSiteAssistant = (text: string, lang: SiteLang): string => withNamedAssistant(text, DEFAULT_ASSISTANT_NAME, lang);

export function siteDict(lang: SiteLang): SiteDict {
  return namedDict<SiteDict>(cache, lang, () => Object.fromEntries(Object.entries(dictFor(site, lang)).map(([k, v]) => [k, withSiteAssistant(v as string, lang)])) as SiteDict);
}

/**
 * `launched` (the LAUNCH switch, 14 Dec 2026): after the owner presses the button, a key `K` reads its after-launch words `post.K` when the store has them (no early access, no waiting list, "Start free"); every other key
 * reads as before. Before the button, nothing changes, and the after-launch words are never on the page.
 */
export function siteT(lang: SiteLang, launched = false): SiteT {
  const dict = siteDict(lang);
  if (!launched) return (key, vars) => fill(claimBeforeLaunch(key, dict[key]), vars); // Meta lead ads says "(soon)" before the button too
  const all = dict as Record<string, string>;
  return (key, vars) => fill(claimAfterLaunch(key, all[`post.${key}`] ?? dict[key]), vars);
}
