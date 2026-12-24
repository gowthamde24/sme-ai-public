import { COLOURS } from "@/lib/api/catalogue";

import { asciiDigits } from "./digits";
import { readSaid, severalIn, type Understood } from "./say";
import { countIn, noStockIn, priceIn, wordsIn } from "./say-price";

/**
 * SEVERAL PRODUCTS IN ONE BREATH ("Dharmavaram pattu saree 9000 rupees, maroon, 3 in stock. Cotton saree 800 rupees and Gadwal saree 4500 rupees."), by the same closed words as one product (./say.ts): no model, nothing sent anywhere.
 * The sentence is cut at full stops, commas, "and", new lines and after an amount with its money word; every piece that has a name of its own and ONE clear price is a product, and what stands behind it ("maroon, 3 in stock") stays with it.
 * A price is never guessed: a second price without a name, a range, a correction or two sizes of one thing leave the whole piece out, and it is named. Used only when `severalIn` says that more than one was named; one product is read as before.
 */
export type SaidMany = {
  items: (Understood<"products"> & { said: string })[];
  /** what is in no product, word for word */
  left: string[];
  /** the part of it that may be a product: it goes back into the box after Save */
  again: string[];
};
export const MAX_SAID = 20;

/** Alone these are no name: a size or a colour of the product before ("Shirt small 100 rupees, large 150 rupees"). */
const NO_NAME = new Set([...COLOURS, ..."small medium large big xl xxl xs l m s one other another it this that price rate cost mrp stock size retail wholesale bulk delivery today yesterday tomorrow last year old earlier హోల్సేల్ రిటైల్ బల్క్ ఈరోజు నిన్న ముందు పాత थोक रिटेल होलसेल आज कल पहले पुराना ಹೋಲ್ಸೇಲ್ ಸಗಟು ರಿಟೇಲ್ ಇಂದು ನಿನ್ನೆ ಮೊದಲು ಹಳೆಯ పెద్ద చిన్న పెద్దది చిన్నది మరొకటి ధర రేటు ఎరుపు ఆకుపచ్చ నీలం పసుపు తెలుపు నలుపు बड़ा बड़ी छोटा छोटी बडा बडी दूसरा दूसरी कीमत दाम लाल हरा हरी नीला नीली पीला पीली सफेद काला काली ದೊಡ್ಡ ಚಿಕ್ಕ ದೊಡ್ಡದು ಚಿಕ್ಕದು ಇನ್ನೊಂದು ಬೆಲೆ ದರ ಕೆಂಪು ಹಸಿರು ನೀಲಿ ಹಳದಿ ಬಿಳಿ ಕಪ್ಪು".split(" ")]);
/** How a word begins that says more about the product before it ("with blouse 900 rupees", "for kids 500 rupees"). */
const MORE = /^(?:with|without|for|including|if|after|before|on|per|extra|same)$/;
/** The little words around a stock count: "3 स्टॉक में". */
/** "Milk 30 rupees half litre", "Rice 1250 rupees 25 kg": the price is for so much, and the name does not say it. */
const PART = /^(?:half|quarter|అర|పావు|సగం|आधा|आधे|आधी|पाव|ಅರ್ಧ|ಕಾಲು)$/;
const forSoMuch = (left: string): boolean => wordsIn(left).some((w, i, all) => PART.test(w.key) || (w.number && all[i + 1]?.closes));
const LITTLE = new Set("में है हैं ఉంది ఉన్నాయి లో ಇದೆ ಇವೆ ನಲ್ಲಿ we have there are is".split(" "));
const CUTS = /\n+|[;|।!?]|,(?!\d)|(?<!\d),|\.(?!\d)|\s(?:and|&|మరియు|और|ಮತ್ತು)(?=\s)/giu;
/** The point of "Rs." and "No." ends nothing. */
const SHORT = /(?:^|[^\p{L}\p{M}])(?:rs|no|mr|dr|m|r|p|రూ|रु|रू|ರೂ)$/iu;

type By = "stop" | "comma" | "and" | "run";
type Seg = { at: number; end: number; /** what stands before it */ by: By };
type Group = { segs: Seg[]; plain: boolean; priced: boolean; bad: boolean; /** words behind the price that are no detail we know */ tail: Seg[] };

export function manyIn(raw: string): SaidMany | null {
  if (!severalIn("products", raw) && !(raw.includes("\n") && severalIn("products", raw.trim().replace(/\s*\n+\s*/g, ", ")))) return null; // (a line of its own is a product of its own)
  const text = asciiDigits(raw); // (the same length)
  const of = (s: Seg) => text.slice(s.at, s.end);

  const segs: Seg[] = [];
  const push = (at: number, end: number, by: By) => {
    const part = raw.slice(at, end);
    if (!/[\p{L}\p{N}]/u.test(part)) return false;
    segs.push({ at: at + part.length - part.trimStart().length, end: at + part.trimEnd().length, by });
    return true;
  };
  let from = 0;
  let by: By = "stop";
  for (const m of text.matchAll(CUTS)) {
    const isAnd = /^\s\S/.test(m[0]);
    if (m[0] === "." && SHORT.test(text.slice(0, m.index))) continue;
    // "one hundred and fifty", "two thousand, five hundred": one amount
    if (isAnd || m[0] === ",") {
      const before = wordsIn(text.slice(0, m.index)).at(-1);
      const behind = wordsIn(text.slice(m.index + m[0].length))[0];
      if (before?.number && behind?.number) continue;
    }
    const next: By = isAnd ? "and" : m[0] === "," ? "comma" : "stop";
    // ("..., and dal": the "and" says more than the comma; a full stop says more than both)
    if (push(from, m.index, by)) by = next;
    else if (by !== "stop") by = next === "stop" ? "stop" : next;
    from = m.index + m[0].length;
  }
  push(from, text.length, by);
  const parts = segs.flatMap((s) => run(s, of(s)));

  const groups: Group[] = [];
  const left: { at: number; text: string; again: boolean }[] = [];
  let cur: Group | null = null;
  const start = (first: Seg[], over: Partial<Group> = {}) => {
    cur = { segs: first, plain: false, priced: false, bad: false, tail: [], ...over };
    groups.push(cur);
    return cur;
  };
  for (const s of parts) {
    const t = of(s);
    const words = wordsIn(t);
    const now = cur as Group | null;
    if (words.some((w) => w.turns) && !detail(t) && (words[0].turns || priceIn(t).price === "") || (now && MORE.test(words[0]?.key ?? "") && priceIn(t).from !== null)) {
      // "no, 1500 not 1200", "offer 450 rupees", "to 500 rupees": more about the one before it
      const g: Group = now ?? start([]);
      const own = words[0].letters && !words[0].turns && !MORE.test(words[0].key) && named(t.slice(0, words.find((w) => w.number || w.turns)?.at));
      if (own) start([s], { plain: true, priced: true, bad: true }); // "Saree 400 to 450 rupees" has a name of its own: only that one is not clear
      else {
        g.segs.push(...g.tail.splice(0), s);
        g.priced = g.bad = true;
      }
      continue;
    }
    if (detail(t)) {
      if (!now) start([s]);
      else (now.tail.length > 0 ? now.tail : now.segs).push(s);
      continue;
    }
    const heard = priceIn(t);
    if (heard.from === null) {
      if (!now) start([s], { plain: true });
      else if (now.priced) now.tail.push(s);
      else if (now.plain && s.by === "stop") start([s], { plain: true }); // "Gadwal saree. Cotton saree. 800 rupees"
      else {
        now.segs.push(s);
        now.plain = true;
      }
      continue;
    }
    const name = readSaid("products", raw.slice(s.at, s.end)).form.name;
    const priceFirst = text.slice(s.at, s.at + heard.from).trim() === "";
    const bad = heard.price === "" || heard.amounts.length > 1;
    if (name !== "" && named(name)) {
      const waiting = now === null ? [] : now.priced ? now.tail : now.segs;
      const last = waiting.at(-1);
      if (now?.bad && priceFirst && s.by !== "stop") now.segs.push(s); // "Rice, 60 rupees dal, 90 rupees sugar"
      else if (now && waiting.length > 0 && priceFirst && (now.plain || now.priced)) {
        // "Rice, 60 rupees dal": whose price is it?
        if (now.priced) start([...now.tail.splice(0), s], { plain: true, priced: true, bad: true });
        else {
          now.segs.push(s);
          now.priced = now.bad = true;
        }
      } else if (now && !now.priced && s.by === "and" && !/\d/.test(now.segs.map(of).join())) {
        now.segs.push(s); // "Salt and pepper 50 rupees", "Red and green saree 900 rupees"
        now.plain = now.priced = true;
        now.bad = bad;
      } else if (now?.priced && last && s.by === "and" && !detail(of(last)) && !/\d/.test(of(last))) start([now.tail.pop() as Seg, s], { plain: true, priced: true, bad }); // "..., salt and pepper 50 rupees"
      else if (now?.priced && now.tail.length === 0 && now.segs.length > 1 && s.by === "and" && colour(of(now.segs[now.segs.length - 1])) && colour(t.split(/\s/)[0])) start([now.segs.pop() as Seg, s], { plain: true, priced: true, bad }); // "..., red and gold saree 900 rupees"
      else start([s], { plain: true, priced: true, bad });
      continue;
    }
    // a price without a name of its own
    if (now && !now.priced && now.plain) {
      now.segs.push(s);
      now.priced = true;
      now.bad = bad || name !== "";
    } else if (now?.priced && now.tail.length > 0 && name === "") {
      // "Gadwal saree, 4500 rupees" behind another product: the words since the last full stop are its name, when they are one name
      const cut = now.tail.map((x) => x.by === "stop").lastIndexOf(true);
      const own = now.tail.splice(cut < 0 ? 0 : cut);
      start([...own, s], { plain: true, priced: true, bad: bad || own.filter((x) => !detail(of(x))).length !== 1 });
    } else {
      const g: Group = now ?? start([]);
      g.segs.push(...g.tail.splice(0), s); // "Saree 400 and 450 rupees", "large 150 rupees": the first price is not sure any more either
      g.priced = g.bad = true;
    }
  }

  const items: (SaidMany["items"][number] & { bare: boolean; at: number })[] = [];
  for (const g of groups) {
    for (const x of g.tail) left.push({ at: x.at, text: raw.slice(x.at, x.end), again: x.by !== "comma" || /\d/.test(of(x)) });
    if (g.segs.length === 0) continue;
    const at = g.segs[0].at;
    const said = raw.slice(at, g.segs[g.segs.length - 1].end);
    const heard = priceIn(said);
    const read = readSaid("products", said);
    if (g.priced && !g.bad && heard.price !== "" && read.form.price === heard.price && !heard.several && !heard.another && named(read.form.name) && !forSoMuch(read.left)) items.push({ ...read, form: { ...read.form, name: read.form.name.replace(/^(?:we|i)\s+(?:also\s+)?(?:have|sell)\s+/i, "") }, said, bare: heard.bare, at });
    else left.push({ at, text: said, again: g.plain || g.priced });
  }
  // "Pipe 110, elbow 90 rupees": beside prices with a money word a bare number may be a size. Alone in the box it is asked by itself.
  const money = items.some((x) => !x.bare);
  const sure = items.filter((x) => !(money && x.bare));
  for (const x of [...items.filter((i) => money && i.bare), ...sure.splice(MAX_SAID)]) left.push({ at: x.at, text: x.said, again: true });
  left.sort((a, b) => a.at - b.at);
  return { items: sure.map(({ form, left: l, fullName, said }) => ({ form, left: l, fullName, said })), left: left.map((x) => x.text), again: left.filter((x) => x.again).map((x) => x.text) };
}

const colour = (t: string): boolean => (COLOURS as readonly string[]).includes(t.trim().toLowerCase());
const named = (name: string): boolean => wordsIn(name).some((w) => w.letters && w.key.length > 1 && !w.number && !w.turns && !w.closes && !NO_NAME.has(w.key));
/** Only a colour, a stock count or a describing word: it belongs to the product before it. */
function detail(t: string): boolean {
  if (priceIn(t).amounts.length > 0 && !priceIn(t).bare) return false;
  const spans = [countIn(t, { from: null, to: null }), noStockIn(t)];
  const rest = spans.reduce((x, m) => (m ? x.slice(0, m.at) + " ".repeat(m.end - m.at) + x.slice(m.end) : x), t).replace(/few left|only a few|made to order|on order|in stock|available/gi, (x) => " ".repeat(x.length));
  return wordsIn(rest).every((w) => (w.letters ? (w.describes && !w.turns) || LITTLE.has(w.key) : !w.number));
}

/** "Rice 60 rupees dal 90 rupees": spoken without a stop. Cut behind each amount that has its money word, when each piece starts with a word; else it stays whole (and is left out). */
function run(s: Seg, t: string): Seg[] {
  const heard = priceIn(t);
  const n = heard.amounts.length;
  if (n < 2 || heard.bare || t.slice(0, heard.amounts[0].from).trim() === "") return [s];
  const words = wordsIn(t);
  const out: Seg[] = [];
  let at = 0;
  for (let i = 0; i < n; i++) {
    let end = heard.amounts[i].to;
    for (const w of words.filter((x) => x.at >= end)) {
      if (!w.closes) break;
      end = w.end;
    }
    if (i === n - 1) end = t.length;
    const own = t.slice(at, end);
    const first = wordsIn(own)[0];
    const mine = heard.amounts[i].from - at;
    if (!first || !first.letters || first.number || first.turns || mine <= 0 || countIn(own.slice(0, mine), { from: null, to: null }) || noStockIn(own.slice(0, mine))) return [s];
    out.push({ at: s.at + at + own.length - own.trimStart().length, end: s.at + at + own.trimEnd().length, by: i === 0 ? s.by : "run" });
    at = end;
  }
  return out;
}
