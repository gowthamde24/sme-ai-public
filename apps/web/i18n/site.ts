import site from "@/i18n/strings/site.json";

import { fill, type Vars } from "@/i18n/fill";
import { DEFAULT_NAME_BY_LANG, withNamedAssistant } from "@/lib/assistant/default-name";
import { DEFAULT_ASSISTANT_NAME } from "@/lib/assistant/name";
import type { SiteLang } from "@/i18n/lang";
import { dictFor, namedDict } from "@/i18n/strings";
import { siteReplyPrice } from "@/lib/screens/flag";
import { claimAfterLaunch } from "@/lib/site/launch-words";
import { PLAN_FACTS } from "@/lib/site/plans";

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
 * With SITE_REPLY_PRICE=1 the sentences "WhatsApp at Meta's price, nothing added" are only half the price (29 Dec 2026): each reads the words that say both, Meta's fee without a markup and what the assistant's own replies cost.
 * Off (unset): every sentence is as it was.
 */
const WITH_REPLY_PRICE: Readonly<Record<string, SiteKey>> = {
  "v9.price.fine": "v9.price.fine.replies",
  "v9.pricing.33": "reply.wa", "v9.try.demo.cost": "reply.wa", "v9.try.testdrive.cost": "reply.wa", "pp.sh.5": "reply.wa", "pp.d.val.whatsapp": "reply.wa", "pp.sh.6": "reply.pp.sh.6",
};
const replyVars: Vars = { free_replies: PLAN_FACTS.freeReplies, reply_price: PLAN_FACTS.repliesPer100 };
const withReplyPrice = (dict: SiteDict, key: string, launched = false): string | null => {
  const other = siteReplyPrice() ? WITH_REPLY_PRICE[key] : undefined;
  return other ? fill((launched ? (dict as Record<string, string>)[`post.${other}`] : undefined) ?? dict[other], replyVars) : null;
};

/**
 * `launched` (the LAUNCH switch, 14 Dec 2026): after the owner presses the button, a key `K` reads its after-launch words `post.K` when the store has them (no early access, no waiting list, "Start free"); every other key
 * reads as before. Before the button, nothing changes, and the after-launch words are never on the page.
 */
export function siteT(lang: SiteLang, launched = false): SiteT {
  const dict = siteDict(lang);
  if (!launched) return (key, vars) => withReplyPrice(dict, key) ?? fill(dict[key], vars);
  const all = dict as Record<string, string>;
  return (key, vars) => withReplyPrice(dict, key, true) ?? fill(claimAfterLaunch(key, all[`post.${key}`] ?? dict[key]), vars);
}
