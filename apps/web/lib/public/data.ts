import { PLAN_FACTS, PUBLIC_PLANS, rupees } from "@/lib/site/plans";
import { ADDRESSES, RESPONSE_DAYS, RESPONSE_HOURS, RETENTION } from "@/lib/site/business";
import type { PubKey } from "@/i18n/public";

import talk from "./talk-types.json";

/**
 * The facts the launch public pages state (pricing, help, status, use policy, refunds, Talk to us). The words are in i18n/strings/public.json (`pub.*`); the numbers and addresses are read from here and from lib/site/plans.ts and
 * lib/site/business.ts, never typed into a string.
 *
 * No free-credit offer is stated while sign-up is closed (1 Dec 2026): the offer comes back with the release that opens sign-up.
 */

/** Payments are non-refundable; in the few cases where one is refunded, the person writes within this many days of the payment (the owner's refund policy, 30 Nov 2026). */
export const REFUND_DAYS = 7;

export type HelpArticle = { slug: string; key: "setup" | "sell" | "number" | "sources" | "billing" | "rules" | "recording" | "delete" | "languages" | "contact"; /** More words people search for, in every language of the site (never drawn). */ find?: string; /** A page of the site that says more: linked under the article. */ more?: "refunds"; /** The wording waits for the owner's approval (what the product tells people on a call): shown with the Draft tag. */ draft?: true };

/** The ten help articles, in the order of the help center. */
export const HELP_ARTICLES: readonly HelpArticle[] = [
  { slug: "set-up-your-assistant", key: "setup" },
  { slug: "add-what-you-sell", key: "sell" },
  { slug: "get-a-phone-number", key: "number" },
  { slug: "connect-lead-sources", key: "sources" },
  {
    slug: "billing-and-credits",
    key: "billing",
    find: "refund refunds refund policy money back cancel cancellation రీఫండ్ రిఫండ్ డబ్బు వాపసు క్యాన్సిల్ रिफ़ंड रिफंड पैसे वापस कैंसल कैंसिल ರೀಫಂಡ್ ರಿಫಂಡ್ ಹಣ ವಾಪಸ್ ಕ್ಯಾನ್ಸಲ್",
    more: "refunds",
  },
  { slug: "calling-rules", key: "rules" },
  { slug: "call-recording", key: "recording" },
  { slug: "delete-your-data", key: "delete" },
  { slug: "languages", key: "languages" },
  { slug: "contact-us", key: "contact" },
];
export const articleBySlug = (slug: string): HelpArticle | null => HELP_ARTICLES.find((a) => a.slug === slug) ?? null;
export const isArticleSlug = (slug: string): boolean => articleBySlug(slug) !== null;

export const articleKeys = (a: HelpArticle): { title: PubKey; summary: PubKey; body: PubKey[] } => ({
  title: `pub.help.${a.key}.t` as PubKey,
  summary: `pub.help.${a.key}.d` as PubKey,
  body: [1, 2, 3].map((n) => `pub.help.${a.key}.${n}` as PubKey),
});

/** The variables the public words take, as text. */
export function pubVars(): Record<string, string | number> {
  return {
    mail: ADDRESSES.support, // one address for help on every public page (M4, 16 Dec 2026)
    privacy: ADDRESSES.privacy,
    gst: PLAN_FACTS.gstPercent,
    minute: PLAN_FACTS.extraMinute, // credits (1 credit = ₹1): the strings carry the word
    number: PLAN_FACTS.extraNumber, // credits a month
    pro: rupees(PUBLIC_PLANS[1].monthly),
    cancel: RETENTION.deletionCancelDays,
    days: RESPONSE_DAYS.requests,
    hours: RESPONSE_HOURS.withdrawal,
    refund_days: REFUND_DAYS,
  };
}

/** The kinds of business in the Talk to us form (the top 15 of reports/business-type-catalogue.md, then "other"): data in talk-types.json, not code. */
export const TALK_TYPES = talk.types as readonly string[];
export type TalkType = string;
export const TALK_TIMES = ["morning", "afternoon", "evening"] as const;
export type TalkTime = (typeof TALK_TIMES)[number];

/**
 * The note area of the status page: an incident is written here by hand, newest first, with the time it started (ISO, India time) and whether it is fixed. An empty list draws "No problems reported". English only (written in a hurry, by a person).
 */
export type Incident = { started: string; title: string; text: string; fixed: boolean };
export const INCIDENTS: readonly Incident[] = [];
