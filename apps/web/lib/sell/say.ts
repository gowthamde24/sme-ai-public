import { COLOURS, type Colour } from "@/lib/api/catalogue";

import { EMPTY } from "./forms";
import { asciiDigits, priceIn } from "./say-price";
import type { PropertyStatus, QtyUnit, SellForm, SellStyle, SizeUnit } from "./types";

/**
 * "Say it" (and typing it): what a plain sentence of the owner means for the five styles, found by CLOSED words and numbers only (no model, nothing sent anywhere), the price and the count in English, Telugu, Hindi and Kannada (./say-price.ts): "Kanjivaram silk saree, 8,500 rupees, red and green, 4 in stock." Words it does not find stay empty
 * and the sheet asks for them; nothing is saved from here, the owner always sees the "I understood" card first. The assistant's own reading of longer talk, photos and sheets is C1's (what-you-sell-web-needs.md, question 4); this keeps the button honest meanwhile.
 */
const num = (s: string): string => s.replace(/,/g, "");
const first = (re: RegExp, text: string): RegExpExecArray | null => re.exec(text);
/** How many there are, in the four languages: "4 in stock", "4 pieces in stock", "స్టాక్ 4", "4 ఉన్నాయి", "4 स्टॉक में", "4 ಸ್ಟಾಕ್ ಇದೆ". */
const PIECES = "(?:(?:pieces?|pcs|bags?|boxes|packets?|పీస్\\S*|పీసులు|బస్తాలు|పెట్టెలు|पीस|नग|बोरी|बोरियां|बोरियाँ|ಪೀಸ್\\S*|ಚೀಲ|ಚೀಲಗಳು)\\s+)?";
const COUNTS = [
  new RegExp(`(\\d[\\d,]*)\\s*${PIECES}(?:in stock|స్టాక్|ఉన్నాయి|స్టాకు|स्टॉक|स्टाक|ಸ್ಟಾಕ್|ಇವೆ)`, "i"),
  /(?:\bhave|\bstock|స్టాక్(?:\u200c?లో)?|स्टॉक(?: में)?|ಸ್ಟಾಕ್(?:\u200c?ನಲ್ಲಿ)?)\s+(\d[\d,]*)(?![\d.])/i,
];
/** (`money` = where the price stands: "in stock 850 rupees" is not a count of 850) */
function countIn(text: string, money: { from: number | null; to: number | null }): { count: string; at: number } | null {
  for (const re of COUNTS) {
    const m = first(re, text);
    if (!m) continue;
    const n = m.index + m[0].indexOf(m[1]);
    if (money.from === null || money.to === null || n < money.from || n >= money.to) return { count: num(m[1]), at: m.index };
  }
  return null;
}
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
const moneyOf = (text: string): string => priceIn(text).price;
const UNITS: [RegExp, QtyUnit][] = [[/\bmetres?\b|\bmeters?\b|\bm\b/i, "metre"], [/\bkg\b|\bkilos?\b/i, "kg"], [/\bsets?\b/i, "set"], [/\bdozens?\b/i, "dozen"], [/\bpieces?\b|\bpcs\b/i, "piece"]];

export function understand<S extends SellStyle>(style: S, raw: string): SellForm[S] {
  const said = raw.replace(/\s+/g, " ").trim();
  const text = asciiDigits(said); // (the same length: a place in one is the same place in the other)
  const f = structuredClone(EMPTY[style]) as SellForm[SellStyle];
  const heard = priceIn(text);
  const count = style === "products" ? countIn(text, heard) : null;
  const name = nameOf(said, [heard.from, count?.at ?? null], heard.to);
  if (style === "products") {
    const p = f as SellForm["products"];
    p.name = name;
    p.price = moneyOf(text);
    const low = text.toLowerCase();
    p.colours = (COLOURS as readonly Colour[]).filter((c) => new RegExp(`\\b${c}\\b`).test(low)).slice(0, 4);
    if (count) p.count = count.count;
    if (/few left|only a few/i.test(text)) p.stock = "few_left";
    else if (/made to order|on order/i.test(text)) p.stock = "made_to_order";
  } else if (style === "services") {
    const s = f as SellForm["services"];
    s.name = name;
    s.price = moneyOf(text);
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
    c.fee = moneyOf(text);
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
    p.price = money ? `${num(money[1])} ${money[2].toLowerCase().startsWith("cr") ? "crore" : "lakh"}` : moneyOf(text);
    const st: PropertyStatus | null = /\bsold\b/i.test(text) ? "sold" : /\bbooked\b/i.test(text) ? "booked" : null;
    if (st) p.status = st;
  } else {
    const p = f as SellForm["pricelist"];
    p.name = name;
    const moq = first(/(?:minimum|min|moq)(?:\s+order)?(?:\s+of)?\s*(\d[\d,]*)/i, text);
    if (moq) p.moq = num(moq[1]);
    for (const [re, unit] of UNITS) if (re.test(text)) { p.unit = unit; break; }
    const rate = moneyOf(text);
    p.rates = [{ fromQty: p.moq, rate }];
  }
  return f as SellForm[S];
}
