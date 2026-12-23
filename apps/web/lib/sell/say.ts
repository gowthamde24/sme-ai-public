import { COLOURS, type Colour } from "@/lib/api/catalogue";

import { EMPTY } from "./forms";
import { asciiDigits } from "./digits";
import { countIn, noStockAt, priceIn } from "./say-price";
import type { PropertyStatus, QtyUnit, SellForm, SellStyle, SizeUnit } from "./types";

/**
 * "Say it" (and typing it): what a plain sentence of the owner means for the five styles, found by CLOSED words and numbers only (no model, nothing sent anywhere), the price and the count in English, Telugu, Hindi and Kannada (./say-price.ts): "Kanjivaram silk saree, 8,500 rupees, red and green, 4 in stock." Words it does not find stay empty
 * and the sheet asks for them; nothing is saved from here, the owner always sees the "I understood" card first. The assistant's own reading of longer talk, photos and sheets is C1's (what-you-sell-web-needs.md, question 4); this keeps the button honest meanwhile.
 */
const num = (s: string): string => s.replace(/,/g, "");
const first = (re: RegExp, text: string): RegExpExecArray | null => re.exec(text);
/** The end of the name: a comma, a full stop (not the point of "2.5 kg"), or a little word that starts the rest ("takes", "costs", "for 200"). */
const NAME_ENDS = /[,;|।]|\.(?!\d)|\b(?:takes|costs?|is)\b|\b(?:for|at)\b(?=\s*(?:₹|rs\b|\d))/i;
/** The name: what comes before the first of these, before the price and before the count; a sentence that STARTS with the price ("420 రూపాయలు సిమెంట్ బస్తా") has its name after it. */
function nameOf(text: string, stops: readonly (number | null)[], after: number | null): string {
  const cut = (from: number) => {
    const rest = text.slice(from);
    const ends = [first(NAME_ENDS, asciiDigits(rest))?.index ?? rest.length, ...stops.filter((n): n is number => n !== null && n >= from).map((n) => n - from)];
    // "सीमेंट की बोरी की [कीमत ...]": the little word that led to the price is not part of the name
    return rest.slice(0, Math.min(...ends)).replace(/\s+/g, " ").trim().replace(/\s(?:का|की|के)$/, "").replace(/[\s:–-]+$/, "").slice(0, 120);
  };
  const head = cut(0);
  return head !== "" || after === null ? head : cut(after);
}
const UNITS: [RegExp, QtyUnit][] = [[/\bmetres?\b|\bmeters?\b|\bm\b/i, "metre"], [/\bkg\b|\bkilos?\b/i, "kg"], [/\bsets?\b/i, "set"], [/\bdozens?\b/i, "dozen"], [/\bpieces?\b|\bpcs\b/i, "piece"]];

/** Did the owner name more than one product? The sheet takes one at a time (a price list has many amounts by nature). */
export const severalIn = (style: SellStyle, raw: string): boolean => {
  if (style === "pricelist" || style === "properties") return false;
  const h = priceIn(raw.replace(/\s+/g, " ").trim());
  return h.several || (style === "products" && h.another);
};

/** What the owner said after the price that is kept nowhere: "shampoo 60", "model 25". It is shown to them, never dropped without a word. */
export function leftOut(style: SellStyle, raw: string, name: string): string {
  if (style !== "products") return "";
  const said = raw.replace(/\s+/g, " ").trim();
  return priceIn(said).left.map((x) => said.slice(x.from, x.to)).filter((x) => !name.includes(x)).join(", ");
}

export function understand<S extends SellStyle>(style: S, raw: string): SellForm[S] {
  const said = raw.replace(/\s+/g, " ").trim();
  const text = asciiDigits(said); // (the same length: a place in one is the same place in the other)
  const f = structuredClone(EMPTY[style]) as SellForm[SellStyle];
  const heard = priceIn(text);
  // a service may say "from 500": that is its own switch ("from"), so the amount after it stands
  const amount = style === "services" ? priceIn(text.replace(/\bfrom\b/i, "    ")).price : heard.price;
  const count = style === "products" ? countIn(text, heard) : null;
  const none = style === "products" ? noStockAt(text) : null;
  const name = nameOf(said, [heard.from, count?.at ?? null, none], heard.to);
  if (style === "products") {
    const p = f as SellForm["products"];
    p.name = name;
    p.price = amount;
    const low = text.toLowerCase();
    p.colours = (COLOURS as readonly Colour[]).filter((c) => new RegExp(`\\b${c}\\b`).test(low)).slice(0, 4);
    if (count) p.count = count.count;
    else if (none !== null) p.count = "0"; // "స్టాక్ లేదు"
    if (/few left|only a few/i.test(text)) p.stock = "few_left";
    else if (/made to order|on order/i.test(text)) p.stock = "made_to_order";
  } else if (style === "services") {
    const s = f as SellForm["services"];
    s.name = name;
    s.price = amount;
    s.priceFrom = /\bfrom\b/i.test(text);
    const h = first(/(\d+(?:\.\d)?)\s*(?:hours?|hrs?)\b/i, text);
    const m = first(/(\d+)\s*(?:minutes?|mins?)\b/i, text);
    if (h) s.minutes = String(Math.round(Number(h[1]) * 60));
    else if (m) s.minutes = m[1];
    if (/not (?:on )?sunday|except sunday/i.test(text)) s.booking = "not_sunday";
    else if (/book ahead|advance/i.test(text)) s.booking = "book_ahead";
    if (/\bat home\b|home visit/i.test(text)) s.place = "at_home";
  } else if (style === "courses") {
    const c = f as SellForm["courses"];
    c.name = name;
    c.fee = amount;
    const b = first(/((?:mon|tue|wed|thu|fri|sat|sun|evening|morning|weekend)[a-z ]*?,?\s*(?:\d{1,2}(?::\d{2})?\s*(?:am|pm)))/i, text);
    if (b) c.batch = b[1].trim().replace(/^./, (x) => x.toUpperCase());
    const seats = first(/(\d+)\s*seats?/i, text);
    if (seats) c.seats = seats[1];
  } else if (style === "properties") {
    const p = f as SellForm["properties"];
    const inAt = first(/^(.*?)\s+in\s+([^,.;]+)/i, text);
    if (inAt) {
      p.name = inAt[1].trim().slice(0, 120);
      p.location = inAt[2].trim().slice(0, 120);
    } else p.name = name;
    const sz = first(/([\d,]+)\s*(sq\.?\s?ft|sqft|sq\.?\s?yd|sqyd|acres?|cents?)\b/i, text);
    if (sz) {
      p.size = num(sz[1]);
      const u = sz[2].toLowerCase().replace(/[.\s]/g, "");
      p.sizeUnit = (u.startsWith("sqy") ? "sq_yd" : u.startsWith("acre") ? "acre" : u.startsWith("cent") ? "cent" : "sq_ft") satisfies SizeUnit;
    }
    const money = first(/([\d.,]+)\s*(lakhs?|lacs?|crores?|cr)\b/i, text);
    p.price = money ? `${num(money[1])} ${money[2].toLowerCase().startsWith("cr") ? "crore" : "lakh"}` : amount;
    const st: PropertyStatus | null = /\bsold\b/i.test(text) ? "sold" : /\bbooked\b/i.test(text) ? "booked" : null;
    if (st) p.status = st;
  } else {
    const p = f as SellForm["pricelist"];
    p.name = name;
    const moq = first(/(?:minimum|min|moq)(?:\s+order)?(?:\s+of)?\s*(\d[\d,]*)/i, text);
    if (moq) p.moq = num(moq[1]);
    for (const [re, unit] of UNITS) if (re.test(text)) { p.unit = unit; break; }
    const rate = amount;
    p.rates = [{ fromQty: p.moq, rate }];
  }
  return f as SellForm[S];
}
