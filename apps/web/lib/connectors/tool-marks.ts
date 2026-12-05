import { MARK_PATHS } from "./marks";

/**
 * The picture of each tool on the Connectors page (owner, 5 Dec 2026: every tool has its OWN mark, one size, one tile style). ONE source: the Simple Icons set (CC0), shipped as paths in `marks.ts`; nothing is fetched at run time.
 * A tool the set has no mark for gets a LETTERED tile in the same style (the first letter of its name), never somebody else's mark; a thing that is not a brand (a website form, a file, e-mail, missed calls) gets a plain line
 * icon in the same tile. The key is the API's own word for the tool (a lead source kind, a connector type, a calendar kind).
 */
export type Mark = { kind: "path"; d: string } | { kind: "icon"; name: "globe" | "file" | "mail" | "missed" | "contact" | "link" } | { kind: "letter"; text: string };

/** key -> the Simple Icons slug (a brand with a mark), or a plain icon, or nothing (a lettered tile). */
const BRAND: Record<string, string> = {
  hubspot: "hubspot",
  google_sheets: "googlesheets",
  sheets: "googlesheets",
  airtable: "airtable",
  notion: "notion",
  meta: "facebook",
  facebook: "facebook",
  instagram: "instagram",
  whatsapp: "whatsapp",
  click_to_whatsapp: "whatsapp",
  google_ads: "googleads",
  google_calendar: "googlecalendar",
  calendly: "calendly",
  shopify: "shopify",
  woocommerce: "woocommerce",
  telegram: "telegram",
};
const PLAIN: Record<string, "globe" | "file" | "mail" | "missed" | "contact" | "link"> = { website: "globe", files: "file", email_forward: "mail", missed_calls: "missed", google_contacts: "contact", web_address: "link" };

/** The tools with no mark in the set (a lettered tile): kept as a list so the owner can be told which they are. (Zoho: the set only has its WIDE wordmark, which reads small beside the square marks; there is no square symbol, so it is a tile too, owner/planner 5 Dec 2026.) */
export const LETTERED = ["zoho_crm", "salesforce", "pipedrive", "freshsales", "leadsquared", "selldo", "kylas", "bitrix24", "calcom", "slack", "indiamart", "justdial"] as const;

/** The mark of a tool by its key; `name` gives the letter when there is no mark. */
export function markOf(key: string, name: string): Mark {
  const slug = BRAND[key];
  const d = slug ? MARK_PATHS[slug] : undefined;
  if (d) return { kind: "path", d };
  const plain = PLAIN[key];
  if (plain) return { kind: "icon", name: plain };
  const letter = (name.trim().match(/[A-Za-z0-9]/)?.[0] ?? "?").toUpperCase();
  return { kind: "letter", text: letter };
}
