import type { QtyUnit, SellForm, SellStyle } from "@/lib/sell/types";
import { LIMITS, sameWords, type Reason } from "@/lib/talk-training/types";

import { MAX_NAMES, type SoldName, type StepId } from "./guided-steps";
import { GROUPED } from "@/lib/grouped-commas";

/**
 * The checks of the guided questions (guided setup v1, owner 22 Dec 2026): the names, the prices, the never-say phrases and the minutes. Loaded only with the questions' own chunk (GuidedSteps.tsx) and on the server;
 * never with Today's first-run gate (setup-logic.ts) nor with the first script of /setup (guided-steps.ts).
 */

/** "Type the names, one per line": the lines, trimmed and with inner spaces made single, empty and repeated ones dropped (case does not make a new one), each at most 120 letters, at most 20. */
export function namesOf(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const name = raw.trim().replace(/\s+/g, " ").slice(0, 120);
    if (name === "" || seen.has(name.toLocaleLowerCase())) continue;
    seen.add(name.toLocaleLowerCase());
    out.push(name);
    if (out.length === MAX_NAMES) break;
  }
  return out;
}
/** The names as SoldName rows: a name already there keeps its id (and whether it was saved), a new one gets a new id. */
export function withIds(names: readonly string[], before: readonly SoldName[], mint: () => string): SoldName[] {
  return names.map((name) => before.find((b) => b.name === name) ?? { name, id: mint(), saved: false });
}

/**
 * The fields the price question asks for each name, by style (no new API: only what the style's own entry holds). A service has ONE price and a "from" mark, so its lowest price is the price and a highest price above
 * it marks it "from" (the highest itself is not kept: the step says so). A course, a property and a price-list line cannot be saved with a price alone, so the one or two other things their entry needs are asked
 * beside it (the batch; where and how big; the smallest order); a size is in sq ft (its label says so), and the unit of a price list is one choice of the owner for the whole step.
 */
export type PriceField = "low" | "high" | "batch" | "location" | "size" | "moq";
export const PRICE_FIELDS: Readonly<Record<Exclude<SellStyle, "products">, readonly PriceField[]>> = {
  services: ["low", "high"],
  courses: ["low", "batch"],
  properties: ["low", "location", "size"],
  pricelist: ["low", "moq"],
};
export type PriceRow = Partial<Record<PriceField, string>>;

/** A typed amount in rupees ("8,500", "₹ 1200.50") as a number, or null. */
export function rupeesTyped(text: string | undefined): number | null {
  const g = (text ?? "").replace(/(\d)\s+(?=\d)/g, "$1_").replace(/^\s*rs\.?|\/-\s*$|[\s₹]/gi, "");
  const t = g.replace(/[,_]/g, "");
  return GROUPED.test(g) && /^\d{1,10}(\.\d{1,2})?$/.test(t) ? Number(t) : null;
}

/** `unit` = what the owner chose for the price-list lines; without it the save is refused: it is never a piece by itself. The form "What you sell" itself sends for one name and its row (the server action checks it with the same rules as the sheet and answers in words). */
export function sellFormOf(style: Exclude<SellStyle, "products">, name: string, row: PriceRow, unit: QtyUnit | null = null): SellForm[Exclude<SellStyle, "products">] {
  const low = (row.low ?? "").trim();
  switch (style) {
    case "services": {
      const lo = rupeesTyped(row.low);
      const hi = rupeesTyped(row.high);
      // no time typed here: "no fixed time", which the owner can change on What you sell
      return { name, minutes: "", price: low, priceFrom: lo !== null && hi !== null && hi > lo, booking: "any_day", place: "" } satisfies SellForm["services"];
    }
    case "courses":
      return { name, batch: (row.batch ?? "").trim(), startsOn: "", fee: low, seats: "", description: "" } satisfies SellForm["courses"];
    case "properties":
      return { name, location: (row.location ?? "").trim(), size: (row.size ?? "").trim(), sizeUnit: "sq_ft", price: low, status: "available", note: "" } satisfies SellForm["properties"];
    case "pricelist": {
      const moq = (row.moq ?? "").trim();
      return { name, moq, unit, rates: [{ fromQty: moq, rate: low }], goodUntil: "" } satisfies SellForm["pricelist"];
    }
  }
}
/** A row is filled when every field but the highest price has something in it (the highest is optional). */
export const rowFilled = (style: Exclude<SellStyle, "products">, row: PriceRow): boolean => PRICE_FIELDS[style].every((f) => f === "high" || (row[f] ?? "").trim() !== "");
/** A highest price that is typed but cannot be read ("15,00", "1500 only"): refused before anything is sent. It used to be dropped silently and the lowest price was saved as the FIXED price, which the assistant could then tell as exact (review, 29 Dec 2026). Empty is fine: the highest price is optional. */
export const highUnreadable = (row: PriceRow): boolean => (row.high ?? "").trim() !== "" && rupeesTyped(row.high) === null;
/** A highest price below the lowest is a typing slip: said before anything is sent. */
export const rangeBackwards = (row: PriceRow): boolean => {
  const lo = rupeesTyped(row.low);
  const hi = rupeesTyped(row.high);
  return lo !== null && hi !== null && hi < lo;
};

/**
 * "What must your assistant never say?": the phrases of Voice & tone's never-say list (talk training `never_say`), matched by the assistant as PHRASES ("free delivery", "extra discount"), not sentences. The phrases already
 * there are kept; the new ones are typed one per line. The contract's limits (2 to 80 letters, at most 20) and its "same phrase" rule (case, spaces and punctuation do not count) are checked here first; the API alone judges
 * amounts and promises (`price_or_promise`).
 */
export function phrasesOf(text: string): string[] {
  return text.split(/\r?\n/).map((l) => l.trim().replace(/\s+/g, " ")).filter((l) => l !== "");
}
export function neverSayProblem(current: readonly string[], added: readonly string[]): Reason | null {
  if (added.some((p) => p.length < LIMITS.neverSay.min || p.length > LIMITS.neverSay.max)) return "invalid";
  if (current.length + added.length > LIMITS.neverSay.count) return "too_many_never_say";
  const all = [...current, ...added].map(sameWords);
  return new Set(all).size !== all.length ? "duplicate" : null;
}

/** About how long the guided setup takes for a typical shop (owner 22 Dec 2026: say it honestly): the questions are counted and timed in `setupMinutes`. */
export const SECONDS_PER_QUESTION = 45;
export const SECONDS_PER_SCREEN = 15;
/** The minutes for these steps: about 45 s for each question (typing or saying one or two things), 2 minutes for the saree photo step, 15 s for each screen that only tells (welcome, assistant, ready); rounded up. */
export function setupMinutes(steps: readonly StepId[]): number {
  const tellOnly: readonly StepId[] = ["shop", "agent", "ready"];
  const seconds = steps.reduce((sum, s) => sum + (tellOnly.includes(s) ? SECONDS_PER_SCREEN : s === "saree" ? 120 : SECONDS_PER_QUESTION), 0);
  return Math.ceil(seconds / 60);
}
/**
 * The minutes Today's button says (it does not read the setup's facts, only whether the business has the catalogue). A typical new shop's Owner gets: welcome, name, address, hours, what you sell, prices, never say,
 * who gets back, try it, assistant, ready = 8 questions x 45 s + 3 screens x 15 s = 6 min 45 s, about 7 minutes. A catalogue (textile) shop has the saree photo step in place of names and prices:
 * 6 questions x 45 s + 2 min + 3 x 15 s = 7 min 15 s, about 8 minutes.
 */
export const typicalMinutes = (catalogue: boolean): number =>
  setupMinutes(catalogue ? ["shop", "name", "address", "hours", "saree", "promises", "callback", "ask", "agent", "ready"] : ["shop", "name", "address", "hours", "sell", "prices", "promises", "callback", "ask", "agent", "ready"]);
