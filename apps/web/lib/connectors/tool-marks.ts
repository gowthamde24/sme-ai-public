import { MARK_PATHS } from "./marks";

/**
 * The picture of each tool on the Connectors page (owner, 5 Dec 2026: every tool has its OWN mark, one size, one tile style). ONE source: the Simple Icons set (CC0), shipped as paths in `marks.ts`; nothing is fetched at run time.
 * A tool the set has no mark for gets a LETTERED tile in the same style (the first letter of its name), never somebody else's mark; a thing that is not a brand (a website form, a file, e-mail, missed calls) gets a plain line
 * icon in the same tile. The key is the API's own word for the tool (a lead source kind, a connector type, a calendar kind).
 */
export type Mark = { kind: "path"; d: string; /** the brand's own colour */ hex: string } | { kind: "image"; /** a file of ours under /public/marks (the vendor's own artwork, in its own colours) */ src: string } | { kind: "icon"; name: "globe" | "file" | "mail" | "missed" | "contact" | "link" } | { kind: "own"; /** a picture we drew ourselves (components/v2/app/connect/own-marks.tsx): what the tool is, no logo copied */ name: "sheet" | "crm-red" | "crm" | "calendar" | "megaphone" | "chat" | "shop" | "book" } | { kind: "letter"; text: string };

/**
 * The brand's OWN colour for each one-colour mark (the colour the Simple Icons set records for the brand: HubSpot orange, WhatsApp green, Facebook blue ...). A mark is drawn in it, never in black, on a light tile.
 */
export const BRAND_HEX: Readonly<Record<string, string>> = {
  airtable: "#18BFFF",
  calendly: "#006BFF",
  facebook: "#0866FF",
  googleads: "#4285F4",
  googlecalendar: "#4285F4",
  googlesheets: "#34A853",
  hubspot: "#FF7A59",
  instagram: "#FF0069",
  notion: "#000000",
  shopify: "#7AB55C",
  telegram: "#26A5E4",
  whatsapp: "#25D366",
  woocommerce: "#96588A",
  zoho: "#E42527",
};
/**
 * The vendor's OWN artwork in its own (often several) colours, kept as a file of ours under public/marks (nothing is fetched from another site at run time): tool key -> the file. A tool listed here shows that file; the source page and the usage terms of each
 * are recorded in docs/connectors-marks.md. A tool not listed uses the one-colour mark of the set in its brand colour, or a lettered tile.
 */
/**
 * Tools whose vendor says, on its own brand/terms page, that the mark may NOT be used without asking first (or not at all): shown as a LETTERED tile until the owner has the vendor's permission (docs/connectors-marks.md has the page and the sentence of each; planner rule, 6 Dec 2026:
 * "if a brand's terms forbid reuse of the mark without permission, use the letter tile for that one"). To show a brand's mark again once permission exists, take its key out of this list: nothing else changes.
 */
export const HELD_FOR_PERMISSION: readonly string[] = ["google_sheets", "sheets", "google_calendar", "google_ads"];
export const COLOUR_FILES: Readonly<Record<string, string>> = {
  // Meta's own brand packs (terms accepted by the owner on 6 Dec 2026): the WhatsApp glyph, the Facebook primary logo (the full circle, never the f alone), the Instagram gradient glyph
  whatsapp: "/marks/whatsapp.svg",
  click_to_whatsapp: "/marks/whatsapp.svg",
  facebook: "/marks/facebook.png",
  meta: "/marks/facebook.png",
  instagram: "/marks/instagram.png",
  // the vendors' own public files (Salesforce and Telegram brand downloads; the others' official app icons published on their own site)
  salesforce: "/marks/salesforce.svg",
  telegram: "/marks/telegram.svg",
  hubspot: "/marks/hubspot.png",
  pipedrive: "/marks/pipedrive.png",
  shopify: "/marks/shopify.png",
  woocommerce: "/marks/woocommerce.png",
  bitrix24: "/marks/bitrix24.png",
  calcom: "/marks/calcom.png",
};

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
export const LETTERED = ["zoho_crm", "freshsales", "leadsquared", "selldo", "kylas", "slack", "indiamart", "justdial"] as const;

/** The mark of a tool by its key; `name` gives the letter when there is no mark. */
/**
 * Tools whose brand mark we do not show (held for permission, or only a wordmark exists) get a picture we DREW ourselves, of what the tool is, instead of a letter in a grey box (owner, 9 Dec 2026). Nothing is copied from the
 * vendor. The brand tools keep their entries in HELD_FOR_PERMISSION / LETTERED: to show a vendor's real mark one day, take the key out of OWN and the old rules apply again.
 */
export const OWN: Readonly<Record<string, Extract<Mark, { kind: "own" }>["name"]>> = {
  google_sheets: "sheet", sheets: "sheet", zoho_crm: "crm-red", freshsales: "crm", leadsquared: "crm", selldo: "crm", kylas: "crm",
  google_calendar: "calendar", google_ads: "megaphone", slack: "chat", indiamart: "shop", justdial: "book",
};
export function markOf(key: string, name: string): Mark {
  const own = OWN[key];
  if (own) return { kind: "own", name: own };
  if (HELD_FOR_PERMISSION.includes(key)) {
    const held = (name.trim().match(/[A-Za-z0-9]/)?.[0] ?? "?").toUpperCase();
    return { kind: "letter", text: held };
  }
  const file = COLOUR_FILES[key];
  if (file) return { kind: "image", src: file };
  const slug = BRAND[key];
  const d = slug ? MARK_PATHS[slug] : undefined;
  if (d && slug && BRAND_HEX[slug]) return { kind: "path", d, hex: BRAND_HEX[slug] };
  const plain = PLAIN[key];
  if (plain) return { kind: "icon", name: plain };
  const letter = (name.trim().match(/[A-Za-z0-9]/)?.[0] ?? "?").toUpperCase();
  return { kind: "letter", text: letter };
}
