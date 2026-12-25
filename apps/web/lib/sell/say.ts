import { COLOURS, type Colour } from "@/lib/api/catalogue";

import { EMPTY } from "./forms";
import { asciiDigits } from "./digits";
import { countIn, newsIn, noStockIn, priceIn, withoutNews } from "./say-price";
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
function nameOf(text: string, stops: readonly (number | null)[], after: number | null): { name: string; at: number } {
  const cut = (from: number) => {
    const rest = text.slice(from);
    const ends = [first(NAME_ENDS, asciiDigits(rest))?.index ?? rest.length, ...stops.filter((n): n is number => n !== null && n >= from).map((n) => n - from)];
    // "सीमेंट की बोरी की [कीमत ...]": the little word that led to the price is not part of the name
    const name = rest.slice(0, Math.min(...ends)).trim().replace(/\s(?:का|की|के)$/, "").replace(/[\s:–-]+$/, "").slice(0, 120);
    return { name, at: from + rest.length - rest.trimStart().length };
  };
  const head = cut(0);
  return head.name !== "" || after === null ? head : cut(after);
}
const UNITS: [RegExp, QtyUnit][] = [[/\bmetres?\b|\bmeters?\b|\bm\b/i, "metre"], [/\bkg\b|\bkilos?\b/i, "kg"], [/\bsets?\b/i, "set"], [/\bdozens?\b/i, "dozen"], [/\bpieces?\b|\bpcs\b/i, "piece"]];

/** Did the owner name more than one product? The sheet takes one at a time (a price list has many amounts by nature). */
export const severalIn = (style: SellStyle, typed: string): boolean => {
  const raw = style === "products" ? withoutNews(typed) : typed;
  if (style === "pricelist" || style === "properties") return false;
  const h = priceIn(raw.replace(/\s+/g, " ").trim());
  return h.several || (style === "products" && h.another);
};

/** Little words that say nothing by themselves: alone they are not "left out". */
const FILLER = new Set(`a an the of for with in at on it its is are was this that these my our we i have has sell and only each per costs cost price rate mrp takes take please also
  ఉంది ఉన్నాయి మరియు ధర రేటు మాత్రమే ఒక్కొక్కటి ఒక్కటి है हैं और का की के को में सिर्फ केवल कीमत दाम भाव रेट हर प्रति एक ಇದೆ ಇವೆ ಮತ್ತು ಬೆಲೆ ದರ ಮಾತ್ರ ಒಂದು`.split(/\s+/).filter(Boolean));
/** A comma, a full stop and the like end a part of the sentence; not the ones inside a number ("8,500", "2.5"). */
const PART_ENDS = /[;|।!?]|[,.](?!\d)|(?<!\d)[,.]/;
type Span = readonly [number, number];
/** The parts of the sentence that no field holds, in the owner's own words. `held` = kept somewhere; `soft` = kept too, but it does not cut a part in two ("very nice blue cloth"). */
function unheld(said: string, held: readonly Span[], soft: readonly Span[]): string {
  const within = (i: number, spans: readonly Span[]) => spans.some(([a, b]) => i >= a && i < b);
  const out: string[] = [];
  let start = -1;
  const close = (end: number) => {
    if (start < 0) return;
    const from = start;
    start = -1;
    const said_ = [...said.slice(from, end).matchAll(/[\p{L}\p{M}\p{N}₹\u200c\u200d]+(?:[.,]\d+)*/gu)].map((m) => ({ at: from + m.index, end: from + m.index + m[0].length, filler: FILLER.has(m[0].toLowerCase()) }));
    while (said_[0]?.filler) said_.shift();
    while (said_[said_.length - 1]?.filler) said_.pop();
    if (said_.some((w) => !w.filler && !within(w.at, soft))) out.push(said.slice(said_[0].at, said_[said_.length - 1].end));
  };
  for (let i = 0; i <= said.length; i++) {
    if (i === said.length || within(i, held) || (PART_ENDS.test(said[i]) && !(/[,.]/.test(said[i]) && /\d/.test(said[i - 1] ?? "") && /\d/.test(said[i + 1] ?? "")))) close(i);
    else if (start < 0) start = i;
  }
  return out.join(", ");
}

export type Understood<S extends SellStyle = SellStyle> = {
  form: SellForm[S];
  /** what was said and no field holds ("shampoo 60", "model 25", "pure silk"): shown to the owner, never dropped without a word */
  left: string;
  /** "Honda Activa 125": the number was taken as the price without a money word; this is the name with it, for when the owner says it is not the price */
  fullName: string | null;
};
export const understand = <S extends SellStyle>(style: S, raw: string): SellForm[S] => readSaid(style, raw).form;

/** What a sentence means for a style, what of it no field holds, and the name with its number. */
export function readSaid<S extends SellStyle>(style: S, typed: string): Understood<S> {
  const news = style === "products" ? newsIn(typed) : []; // "New stock came. Cotton saree 800"
  const raw = news.length > 0 ? withoutNews(typed) : typed;
  const said = raw.replace(/\s+/g, " ").trim();
  const text = asciiDigits(said); // (the same length: a place in one is the same place in the other)
  const f = structuredClone(EMPTY[style]) as SellForm[SellStyle];
  const heard = priceIn(text);
  // a service may say "from 500": that is its own switch ("from"), so the amount after it stands
  const amount = style === "services" ? priceIn(text.replace(/\bfrom\b/i, "    ")).price : heard.price;
  const count = style === "products" ? countIn(text, heard) : null;
  const none = style === "products" ? noStockIn(text) : null;
  const { name, at } = nameOf(said, [heard.from, count?.at ?? null, none?.at ?? null], heard.to);
  const held: Span[] = [[at, at + name.length]];
  const soft: Span[] = [];
  /** A phrase a field holds: it is not "left out". */
  const take = (re: RegExp): RegExpExecArray | null => {
    const m = re.exec(text);
    if (m) held.push([m.index, m.index + m[0].length]);
    return m;
  };
  if (amount !== "" && heard.from !== null && heard.to !== null) held.push([heard.from, heard.to]);
  if (count) held.push([count.at, count.end]);
  if (none) held.push([none.at, none.end]);
  if (style === "products") {
    const p = f as SellForm["products"];
    p.name = name;
    p.price = amount;
    const low = text.toLowerCase();
    p.colours = (COLOURS as readonly Colour[]).filter((c) => new RegExp(`\\b${c}\\b`).test(low)).slice(0, 4);
    for (const c of p.colours) for (const m of low.matchAll(new RegExp(`\\b${c}\\b`, "g"))) soft.push([m.index, m.index + c.length]);
    if (count) p.count = count.count;
    else if (none !== null) p.count = "0"; // "స్టాక్ లేదు"
    if (take(/few left|only a few/i)) p.stock = "few_left";
    else if (take(/made to order|on order/i)) p.stock = "made_to_order";
    take(/\b(?:in stock|available)\b/i); // (what every new item is)
  } else if (style === "services") {
    const s = f as SellForm["services"];
    s.name = name;
    s.price = amount;
    s.priceFrom = take(/\bfrom\b/i) !== null;
    const h = take(/(\d+(?:\.\d)?)\s*(?:hours?|hrs?)\b/i);
    const m = h ? null : take(/(\d+)\s*(?:minutes?|mins?)\b/i);
    if (h) s.minutes = String(Math.round(Number(h[1]) * 60));
    else if (m) s.minutes = m[1];
    if (take(/not (?:on )?sundays?|except sundays?/i)) s.booking = "not_sunday";
    else if (take(/book ahead|(?:book )?(?:in )?advance/i)) s.booking = "book_ahead";
    else take(/(?:book )?any ?day/i);
    if (take(/\bat home\b|home visits?/i)) s.place = "at_home";
  } else if (style === "courses") {
    const c = f as SellForm["courses"];
    c.name = name;
    c.fee = amount;
    const b = take(/((?:mon|tue|wed|thu|fri|sat|sun|evening|morning|weekend)[a-z ]*?,?\s*(?:\d{1,2}(?::\d{2})?\s*(?:am|pm)))/i);
    if (b) c.batch = b[1].trim().replace(/^./, (x) => x.toUpperCase());
    const seats = take(/(\d+)\s*seats?/i);
    if (seats) c.seats = seats[1];
  } else if (style === "properties") {
    const p = f as SellForm["properties"];
    const inAt = take(/^(.*?)\s+in\s+([^,.;]+)/i);
    if (inAt) {
      p.name = inAt[1].trim().slice(0, 120);
      p.location = inAt[2].trim().slice(0, 120);
    } else p.name = name;
    const sz = take(/([\d,]+)\s*(sq\.?\s?ft|sqft|sq\.?\s?yd|sqyd|acres?|cents?)\b/i);
    if (sz) {
      p.size = num(sz[1]);
      const u = sz[2].toLowerCase().replace(/[.\s]/g, "");
      p.sizeUnit = (u.startsWith("sqy") ? "sq_yd" : u.startsWith("acre") ? "acre" : u.startsWith("cent") ? "cent" : "sq_ft") satisfies SizeUnit;
    }
    const money = take(/([\d.,]+)\s*(lakhs?|lacs?|crores?|cr)\b/i);
    p.price = money ? `${num(money[1])} ${money[2].toLowerCase().startsWith("cr") ? "crore" : "lakh"}` : amount;
    const st: PropertyStatus | null = take(/\bsold\b/i) ? "sold" : take(/\bbooked\b/i) ? "booked" : null;
    take(/\bavailable\b/i);
    if (st) p.status = st;
  } else {
    const p = f as SellForm["pricelist"];
    p.name = name;
    const moq = take(/(?:minimum|min|moq)(?:\s+order)?(?:\s+of)?\s*(\d[\d,]*)/i);
    if (moq) p.moq = num(moq[1]);
    for (const [re, unit] of UNITS) if (take(re)) { p.unit = unit; break; }
    const rate = amount;
    p.rates = [{ fromQty: p.moq, rate }];
  }
  return { form: f as SellForm[S], left: [...news.map((n) => typed.slice(n.at, n.end).trim()), unheld(said, held, soft)].filter(Boolean).join(", "), fullName: heard.bare && amount !== "" && heard.to !== null ? said.slice(at, heard.to).trim() : null };
}
