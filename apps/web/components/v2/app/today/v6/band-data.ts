import { hasModule } from "@/lib/packs/has";
import { formatRupeesShort } from "@/lib/money";

import type { NeedsCard } from "../types";

/**
 * Today's dark band, the data (design system v6, the final Today). Pure: no fetch, no React. Everything here is built from what Today already reads (the cards that wait, the store's visits, the new leads count); a number that cannot be read is null and the band leaves that piece out, never a made-up figure.
 */

/** The pieces of the briefing's first sentence: enquiries and visits booked. A piece that is null is not said. */
export type BandFacts = { enquiries: number | null; visits: number | null };
export type LinePiece = { key: "enq" | "visits"; n: number };

export function linePieces(f: BandFacts): LinePiece[] {
  const out: LinePiece[] = [];
  if (f.enquiries !== null && f.enquiries >= 0) out.push({ key: "enq", n: f.enquiries });
  if (f.visits !== null && f.visits >= 0) out.push({ key: "visits", n: f.visits });
  return out;
}

/** The decision at the top of the person's list, for the briefing's link: a quote waiting for the OK (its amount and the customer, opening the quote) is the one the briefing names. null = no quote with an amount waits. */
export type TopDecision = { amountText: string; name: string; href: string };
/** A card the briefing may name: a quote waiting for the OK, with an amount. */
const isQuoteWithAmount = (c: NeedsCard): c is NeedsCard & { type: "item" } => c.type === "item" && (c.item.kind === "quote_approval" || c.item.kind === "material_quote_approval") && typeof c.item.amount_paise === "number" && c.item.amount_paise > 0;
export function topDecision(needs: readonly NeedsCard[] | null): TopDecision | null {
  for (const c of needs ?? []) {
    if (isQuoteWithAmount(c)) return { amountText: formatRupeesShort(c.item.amount_paise as number), name: c.item.customer, href: c.item.href };
  }
  return null;
}
/**
 * How many quotes the briefing could name. With none or one, which one it names does not depend on the order of the list, so the briefing can be drawn before Lead Desk's items have joined (they re-sort the list, newest first); with two or more it
 * waits for them, so it still names the quote at the top of "Needs you".
 */
export function quoteCandidates(needs: readonly NeedsCard[] | null): number {
  return (needs ?? []).filter(isQuoteWithAmount).length;
}

/** The example instructions the composer cycles through as its ghost text (real things the assistant does). */
export const PLACEHOLDER_KEYS = ["tv6.ph.1", "tv6.ph.2", "tv6.ph.3", "tv6.ph.4"] as const;
/** What the workspace's business type can do, for the composer's examples and chips: a clinic, a school or a real estate agent has no quotes or Lead Finder, so the box never suggests them (10 Dec 2026). Absent = everything, as before. */
export type BandCan = { quotes?: boolean; finder?: boolean };
/** The ghost examples this workspace can really do: the quote example only with the quotes module, the find-businesses example only with the Lead Finder. */
export function placeholderKeys(can: BandCan = {}): readonly (typeof PLACEHOLDER_KEYS)[number][] {
  return PLACEHOLDER_KEYS.filter((k) => (k === "tv6.ph.3" ? can.quotes !== false : k === "tv6.ph.4" ? can.finder !== false : true));
}
/** The chips this workspace can really do (the Quote chip only with the quotes module). */
/**
 * The examples of the assistant's box, chosen from what the page already knows (planner, 25 Dec 2026: the fixed ones did not fit; no extra request, no AI, no names). It starts with one calm line, then changes between examples
 * that fit THIS shop and that the assistant can really answer in this workspace (checked against its tools: get_today, list_enquiries/list_leads, send_catalogue_items, draft_reply, draft_quote). Left out on purpose: visits
 * and appointments (the assistant has no tool for them yet), missed calls (the page does not know them), tables (no restaurant tool).
 */
/** `modules`: the modules of this shop's business type, as the registry says (code asks for a module, never for a business type: blueprint section 13) */
export type BandHints = { waiting?: number | null; modules?: readonly string[] | null };
export function exampleKeys(hints: BandHints = {}, can: BandCan = {}): string[] {
  const out = ["tv6.ex.lead"];
  if ((hints.waiting ?? 0) > 0) out.push("tv6.ex.waiting");
  // a shop that sells from a catalogue can send it; a shop with programmes has admissions to ask about
  if (hasModule({ modules: hints.modules ?? [] }, "catalogue")) out.push("tv6.ex.sarees");
  if (hasModule({ modules: hints.modules ?? [] }, "programmes")) out.push("tv6.ex.admission");
  out.push("tv6.ex.today", "tv6.ex.message");
  if (can.quotes !== false) out.push("tv6.ex.quote");
  return out.slice(0, 6);
}

export function chipsFor(can: BandCan = {}): readonly (typeof CHIPS)[number][] {
  return CHIPS.filter((c) => (c.id === "quote" ? can.quotes !== false : true));
}
/** The three chips: each prefills the input with the start of an instruction. */
export const CHIPS = [
  { id: "call", label: "tv6.chip.call", fill: "tv6.chip.call.fill" },
  { id: "whatsapp", label: "tv6.chip.wa", fill: "tv6.chip.wa.fill" },
  { id: "quote", label: "tv6.chip.quote", fill: "tv6.chip.quote.fill" },
] as const;

/**
 * The ghost completion of what is typed: the rest of the first example that begins with it (not case-sensitive, at least two letters typed). Tab accepts it. Empty text has no ghost here (the cycling example is drawn instead). null = nothing to offer.
 */
export function ghostOf(text: string, examples: readonly string[]): string | null {
  const typed = text.trimStart();
  if (typed.trim().length < 2) return null;
  const low = typed.toLowerCase();
  const hit = examples.find((e) => e.length > typed.length && e.toLowerCase().startsWith(low));
  return hit ? hit.slice(typed.length) : null;
}
