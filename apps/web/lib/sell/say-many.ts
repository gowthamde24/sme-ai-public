import { COLOURS } from "@/lib/api/catalogue";

import { asciiDigits } from "./digits";
import { readSaid, severalIn, type Understood } from "./say";
import { countIn, newsIn, noStockIn, notSaleIn, priceIn, withoutNews, wordsIn, workMoney } from "./say-price";

/**
 * SEVERAL PRODUCTS IN ONE BREATH ("Dharmavaram pattu saree 9000 rupees, maroon, 3 in stock. Cotton saree 800 rupees and Gadwal saree 4500 rupees."), by the same closed words as one product (./say.ts): no model, nothing sent anywhere.
 * The sentence is cut at full stops, commas, "and", new lines and after an amount with its money word; every piece that has a name of its own and ONE clear price is a product, and what stands behind it ("maroon, 3 in stock") stays with it.
 * A price is never guessed: a second price without a name, a range, a correction or two sizes of one thing leave the whole piece out, and it is named. Used only when `severalIn` says that more than one was named; one product is read as before.
 */
export type SaidMany = {
  items: (Understood<"products"> & { said: string })[];
  /** what is in no product, word for word */
  left: string[];
  /** the same words: they go back into the box after Save (nothing that was said is lost) */
  again: string[];
};
export const MAX_SAID = 20;

/** Alone these are no name: a size or a colour of the product before ("Shirt small 100 rupees, large 150 rupees"). */
const NO_NAME = new Set([...COLOURS, ..."small medium large big xl xxl xs l m s one other another it this that का की के को में से పై మీద యొక్క ಗೆ ನ price rate cost mrp stock size my our your his their them these those is are was at so just only item items product products piece pieces retail wholesale bulk delivery today yesterday tomorrow last year old earlier we i sell selling making labour labor credit మేకింగ్ లేబర్ मेकिंग लेबर ಮೇಕಿಂಗ್ ಲೇಬರ್ హోల్సేల్ రిటైల్ బల్క్ ఈరోజు నిన్న ముందు పాత थोक रिटेल होलसेल आज कल पहले पुराना ಹೋಲ್ಸೇಲ್ ಸಗಟು ರಿಟೇಲ್ ಇಂದು ನಿನ್ನೆ ಮೊದಲು ಹಳೆಯ పెద్ద చిన్న పెద్దది చిన్నది మరొకటి ధర రేటు ఎరుపు ఆకుపచ్చ నీలం పసుపు తెలుపు నలుపు बड़ा बड़ी छोटा छोटी बडा बडी दूसरा दूसरी कीमत दाम लाल हरा हरी नीला नीली पीला पीली सफेद काला काली ದೊಡ್ಡ ಚಿಕ್ಕ ದೊಡ್ಡದು ಚಿಕ್ಕದು ಇನ್ನೊಂದು ಬೆಲೆ ದರ ಕೆಂಪು ಹಸಿರು ನೀಲಿ ಹಳದಿ ಬಿಳಿ ಕಪ್ಪು".split(" ")]);
/** How a word begins that says more about the product before it ("with blouse 900 rupees", "for kids 500 rupees"). */
const MORE = /^(?:with|without|for|including|if|after|before|on|per|extra|same|free)$/;
/** "Milk 30 rupees half litre", "Rice 1250 rupees 25 kg": the price is for so much, and the name does not say it. */
const PART = /^(?:half|quarter|అర|పావు|సగం|आधा|आधे|आधी|पाव|ಅರ್ಧ|ಕಾಲು)$/;
const forSoMuch = (left: string): boolean => wordsIn(left).some((w, i, all) => PART.test(w.key) || (w.number && all[i + 1]?.closes));
/** A price of something else than one product: a service with it, a set, a sum. A piece with an amount and one of these is never a product. */
const EXTRA = /^(?:deliver\S*|shipping|courier|transport\S*|packing|installation|fitting|stitching|charges?|extra|wastage|commission|udh?aa?r|majuri|maz?doori|kooli|tarugu|తరుగు\S*|వేస్టేజ్\S*|మజూర[ిీ]\S*|కూలీ|కమీషన్|కమిషన్|ఉద్దెర|అప్పు\S*|वेस्टेज|मजदूरी|मजूरी|कमीशन|उधार|ವೇಸ್ಟೇಜ್|ಮಜೂರಿ\S*|ಕೂಲಿ\S*|ಕಮಿಷನ್|ಕಮಿಶನ್|ಸಾಲ|ಉದರಿ|saath|sath|sahit|tho|jothe|kosam|liye|డెలివరీ\S*|డెలివరి\S*|షిప్పింగ్|కొరియర్|ట్రాన్స్పోర్ట్|ప్యాకింగ్|ఫిట్టింగ్|కుట్టు\S*|ఛార్జ\S*|చార్జ\S*|\S*తో|\S*తోపాటు|లేకుండా|కోసం|అదనం\S*|డిస్పాచ్|डिलीवरी|डिलिवरी|डेलिवरी|शिपिंग|कूरियर|कोरियर|ट्रांसपोर्ट|पैकिंग|फिटिंग|सिलाई|चार्ज\S*|ढुलाई|भाडा|साथ|सहित|बिना|लिए|लिये|अतिरिक्त|एक्स्ट्रा|ಡೆಲಿವರಿ\S*|ಶಿಪ್ಪಿಂಗ್|ಕೊರಿಯರ್|ಪ್ಯಾಕಿಂಗ್|ಫಿಟ್ಟಿಂಗ್|ಹೊಲಿಗೆ\S*|ಚಾರ್ಜ್\S*|ಜೊತೆ\S*|\S*ೊಂದಿಗೆ|ಸಹಿತ|ಇಲ್ಲದೆ|ಇಲ್ಲದೇ|ಹೆಚ್ಚುವರಿ|\S*ಗಾಗಿ|ಎಕ್ಸ್ಟ್ರಾ)$/;
const extra = (w: { key: string }, i: number, all: readonly { key: string }[]): boolean => EXTRA.test(w.key) || workMoney(all, i);
/** A kind of price or a sum. With an amount: never a product. Alone ("Wholesale. Saree 600 rupees ..."): it may be said of every price, so nothing is read. */
const KIND = /^(?:retail\S*|wholesal\S*|bulk|dealers?|distributors?|resellers?|agents?|total|sum|both|together|combo|altogether|kul|mottam|ottu|dono|donon|rendu|eradu|sale|clearance|online|offline|website|amazon|flipkart|yesterday|tomorrow|last|హోల్సేల్\S*|టోకు|రిటైల్\S*|బల్క్\S*|డీలర్\S*|మొత్తం\S*|టోటల్|రెండూ|రెండింటి\S*|కలిపి|సేల్\S*|ఆన్లైన్\S*|నిన్న\S*|రేపు\S*|थोक|होलसेल|रिटेल|डीलर\S*|कुल|टोटल|दोनों|दोनो|मिलाकर|सेल|ऑनलाइन|आनलाइन|कल|ಹೋಲ್ಸೇಲ್\S*|ಸಗಟು|ರಿಟೇಲ್\S*|ಡೀಲರ್\S*|ಒಟ್ಟು\S*|ಟೋಟಲ್|ಎರಡೂ|ಎರಡಕ್ಕೂ|ಸೇರಿ\S*|ಸೇಲ್\S*|ಆನ್ಲೈನ್\S*|ನಿನ್ನೆ\S*|ನಾಳೆ\S*)$/;
/** A day in such news is no kind of price: "कल नया माल आएगा". */
const DAY = /^(?:yesterday|tomorrow|నిన్న\S*|రేపు\S*|कल|ನಿನ್ನೆ\S*|ನಾಳೆ\S*)$/;
/** Praise: no name, and it changes no price. */
const PRAISE = new Set("very quality good nice best super superb excellent great beautiful fine first class top చాలా మంచి క్వాలిటీ నాణ్యత నాణ్యమైన బాగుంటుంది బాగుంది సూపర్ बहुत अच्छी अच्छा बढिया बेहतरीन क्वालिटी सुंदर सुपर मस्त ತುಂಬಾ ತುಂಬ ಒಳ್ಳೆಯ ಒಳ್ಳೆ ಕ್ವಾಲಿಟಿ ಗುಣಮಟ್ಟ ಗುಣಮಟ್ಟದ ಚೆನ್ನಾಗಿದೆ ಸೂಪರ್ ಸುಂದರ".split(" "));
/** Colours as they are said, in the four languages. */
const COLOUR = new Set([...COLOURS, ..."golden grey gray colour color ఎరుపు ఆకుపచ్చ పచ్చ నీలం పసుపు తెలుపు నలుపు గులాబీ మెరూన్ లాల लाल हरा हरी हरे नीला नीली पीला पीली सफेद काला काली गुलाबी सुनहरा ಕೆಂಪು ಹಸಿರು ನೀಲಿ ಹಳದಿ ಬಿಳಿ ಕಪ್ಪು ಗುಲಾಬಿ".split(" ")]);
/** The little words around a stock count: "3 स्टॉक में". */
const LITTLE = new Set("में है हैं ఉంది ఉన్నాయి లో ಇದೆ ಇವೆ ನಲ್ಲಿ we have there are is and మరియు और ಮತ್ತು का की के".split(" "));
const CUTS = /\n+|[;|।!?]|,(?!\d)|(?<!\d),|\.(?!\d)|\s(?:and|&|మరియు|और|ಮತ್ತು)(?=\s)/giu;
/** The point of "Rs." and "No." ends nothing. */
const SHORT = /(?:^|[^\p{L}\p{M}])(?:rs|no|mr|dr|m|r|p|రూ|रु|रू|ರೂ)$/iu;

type By = "stop" | "comma" | "and" | "run";
type Seg = { at: number; end: number; /** what stands before it */ by: By };
/** "1. Rice", "2) Dal", "- Sugar": the marks of a written list are no words of a product. Every character keeps its place; the numbers must run 1, 2, 3 ... */
function withoutMarks(raw: string): string {
  const text = asciiDigits(raw);
  const marks = [...text.matchAll(/(^|\s)\(?(\d{1,2})[.)](?=\s)/g)];
  const out = [...raw];
  if (out.length !== raw.length) return raw; // (a character of two places: left as it was written)
  if (marks.length > 1 && text.slice(0, marks[0].index).trim() === "" && marks.every((m, i) => Number(m[2]) === i + 1)) {
    for (const m of marks) for (let i = m.index; i < m.index + m[0].length; i++) out[i] = i === m.index + m[1].length ? "\n" : raw[i] === "\n" ? "\n" : " ";
  }
  for (const m of text.matchAll(/^[ \t]*[-–—•*·][ \t]+/gm)) for (let i = m.index; i < m.index + m[0].length; i++) out[i] = " ";
  return out.join("");
}

type Group = { segs: Seg[]; plain: boolean; priced: boolean; bad: boolean; /** words behind the price that are no detail we know */ tail: Seg[] };

export function manyIn(typed: string): SaidMany | null {
  const marked = withoutMarks(typed);
  const news = newsIn(marked).map((n) => ({ at: n.at, text: marked.slice(n.at, n.end).trim() }));
  if (news.some((n) => wordsIn(n.text).some((w) => KIND.test(w.key) && !DAY.test(w.key)))) return { items: [], left: [typed.trim()], again: [typed.trim()] }; // "Wholesale stock came. ..."
  const raw = withoutNews(marked);
  if (severalIn("products", raw) || (raw.includes("\n") && severalIn("products", raw.trim().replace(/\s*\n+\s*/g, ", ")))) return takeApart(raw, news); // (a line of its own is a product of its own)
  // "60 rupees rice, 90 rupees dal": every price before its name; anything else is one product, read as before
  const heard = priceIn(raw.replace(/\s+/g, " ").trim());
  const back = heard.amounts.length > 1 && heard.from === 0 ? takeApart(raw, news) : null;
  return back && back.items.length > 1 ? back : null;
}

function takeApart(raw: string, news: { at: number; text: string }[]): SaidMany {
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
      if (before?.number && behind?.number && !(/^\d/.test(before.key) && /^\d/.test(behind.key))) continue; // (two figures are two numbers)
    }
    const next: By = isAnd ? "and" : m[0] === "," ? "comma" : "stop";
    // ("..., and dal": the "and" says more than the comma; a full stop says more than both)
    if (push(from, m.index, by)) by = next;
    else if (by !== "stop") by = next === "stop" ? "stop" : next;
    from = m.index + m[0].length;
  }
  push(from, text.length, by);
  const parts = segs.flatMap((s) => run(s, of(s)));
  const nothing = (): SaidMany => {
    const all = [...news, ...segs.map((s) => ({ at: s.at, text: raw.slice(s.at, s.end) }))].sort((a, b) => a.at - b.at).map((x) => x.text);
    return { items: [], left: all, again: all };
  };
  const has = (s: Seg, re: RegExp) => wordsIn(of(s)).some((w) => re.test(w.key));
  const spoils = (t: string) => wordsIn(t).some((w, i, all) => extra(w, i, all) || KIND.test(w.key));
  const priced = parts.map((s) => priceIn(of(s)).from);
  const first = (s: Seg, from: number | null) => from !== null && of(s).slice(0, from).trim() === "";
  // what the shop pays, earns or used to take, or a word that may be said of every price: whose it is cannot be said
  if (notSaleIn(text) || parts.some((s, i) => priced[i] === null && has(s, KIND))) return nothing();
  // "60 rupees rice, 90 rupees dal": every price before its name, or none; a text that starts with a price and goes on the other way is not read
  const own = (s: Seg) => named(readSaid("products", raw.slice(s.at, s.end)).form.name);
  const backwards = parts.map((s, i) => first(s, priced[i]) && own(s));
  const head = parts.findIndex((s) => !detail(of(s)));
  const allBackwards = head >= 0 && backwards[head] && parts.every((_, i) => priced[i] === null || backwards[i]);
  if (head >= 0 && first(parts[head], priced[head]) && !allBackwards) return nothing();
  const mixed = !allBackwards && backwards.some(Boolean);
  // "Red, cotton saree 800 rupees, green, silk saree 4500 rupees": the colour before its product, so no colour or count between two products is sure
  const before = parts.some((s, i) => {
    if (!detail(of(s)) || (i > 0 && s.by !== "stop")) return false;
    const next = parts.findIndex((x, j) => j > i && !detail(of(x)));
    return next > 0 && (i === 0 || (parts[next].by !== "stop" && parts.slice(i + 1, next).every((x) => x.by !== "stop")));
  });

  // "Cotton saree 800 rupees, green, silk saree 4500 rupees": the green one is either, unless another colour shows that they stand behind their product
  const tint = (s: Seg) => detail(of(s)) && wordsIn(of(s)).some((w) => COLOUR.has(w.key));
  const follower = (i: number) => parts.findIndex((x, j) => j > i && !detail(of(x)));
  const closed = (i: number) => follower(i) < 0 || parts.slice(i + 1, follower(i) + 1).some((x) => x.by === "stop");
  const behind = parts.some((s, i) => tint(s) && closed(i));

  const groups: Group[] = [];
  const left: { at: number; text: string }[] = [...news];
  let cur: Group | null = null;
  const start = (first: Seg[], over: Partial<Group> = {}) => {
    cur = { segs: first, plain: false, priced: false, bad: false, tail: [], ...over };
    groups.push(cur);
    return cur;
  };
  for (const [i, s] of parts.entries()) {
    const t = of(s);
    const words = wordsIn(t);
    const now = cur as Group | null;
    if (words.some((w) => w.turns) && !detail(t) && (words[0].turns || priceIn(t).price === "") || (now && MORE.test(words[0]?.key ?? "") && priceIn(t).from !== null) || (priced[i] !== null && spoils(t))) {
      // "no, 1500 not 1200", "offer 450 rupees", "to 500 rupees": more about the one before it
      const g: Group = now ?? start([]);
      const mine = words[0].letters && !words[0].turns && !MORE.test(words[0].key) && named(t.slice(0, words.find((w, k) => w.number || w.turns || extra(w, k, words) || KIND.test(w.key))?.at));
      if (mine) start([s], { plain: true, priced: true, bad: true }); // "Saree 400 to 450 rupees" has a name of its own: only that one is not clear
      else {
        g.segs.push(...g.tail.splice(0), s);
        g.priced = g.bad = true;
      }
      continue;
    }
    if (detail(t)) {
      if (!now) start([s]);
      else if (now.priced && (before || (tint(s) && !behind && !closed(i) && parts[i + 1]?.by !== "and"))) left.push({ at: s.at, text: raw.slice(s.at, s.end) });
      else (now.tail.length > 0 ? now.tail : now.segs).push(s);
      continue;
    }
    const heard = priceIn(t);
    if (heard.from === null) {
      // "Soap 60 rupees, 90", "..., large 90": a second number for the one before it
      const second = lone(words); // ("60 rupees, 90 rice, 45 rupees")
      if (now?.priced && (second || (!named(t) && words.some((w) => w.number)))) {
        if (second && named(t)) now.tail.push(s);
        else now.segs.push(...now.tail.splice(0), s);
        now.bad = true;
        continue;
      }
      if (!now) start([s], { plain: true });
      else if (now.priced && allBackwards && s.by === "and") {
        now.segs.push(s); // "90 rupees salt and pepper": one name or two?
        now.bad = true;
      } else if (now.priced) now.tail.push(s);
      else if (now.plain && s.by === "stop") start([s], { plain: true }); // "Gadwal saree. Cotton saree. 800 rupees"
      else {
        now.segs.push(s);
        now.plain = true;
      }
      continue;
    }
    const name = readSaid("products", raw.slice(s.at, s.end)).form.name;
    const priceFirst = text.slice(s.at, s.at + heard.from).trim() === "";
    // "Sugar 90 rupees salt and pepper 50 rupees": where the name starts cannot be said
    const dangling = i > 0 && s.by === "and" && endsInName(of(parts[i - 1]));
    const stray = now !== null && s.by !== "stop" && lone(words) && heard.from > 0; // "Soap 60 rupees, 90 rice 45 rupees": the 90 is nobody's
    const bad = dangling || stray || heard.price === "" || heard.amounts.length > 1 || (mixed && backwards[i]);
    if (now && stray) now.bad = true;
    if (name !== "" && named(name)) {
      const waiting = now === null ? [] : now.priced ? now.tail : now.segs;
      const last = waiting.at(-1);
      if (now?.bad && priceFirst && !allBackwards && s.by !== "stop") now.segs.push(s); // "Rice, 60 rupees dal, 90 rupees sugar"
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
      start([...own, s], { plain: true, priced: true, bad: bad || own.filter((x) => !detail(of(x))).length !== 1 || own.some((x) => x.by === "and" && endsInName(of(parts[parts.indexOf(x) - 1]))) });
    } else {
      const g: Group = now ?? start([]);
      g.segs.push(...g.tail.splice(0), s); // "Saree 400 and 450 rupees", "large 150 rupees": the first price is not sure any more either
      g.priced = g.bad = true;
    }
  }

  const items: (SaidMany["items"][number] & { bare: boolean; at: number; key: string })[] = [];
  const keyOf = (name: string) => wordsIn(name).filter((w) => !PRAISE.has(w.key)).map((w) => w.key).join(" ");
  for (const g of groups) {
    for (const x of g.tail) left.push({ at: x.at, text: raw.slice(x.at, x.end) });
    if (g.segs.length === 0) continue;
    const at = g.segs[0].at;
    const said = raw.slice(at, g.segs[g.segs.length - 1].end);
    const heard = priceIn(said);
    const read = readSaid("products", said);
    const name = read.form.name.replace(/^(?:we|i)\s+(?:also\s+)?(?:have|sell)\s+/i, "");
    // in a text that goes both ways a price counts only when it stands in one piece with its name
    const whole = !mixed || parts.some((x, i) => x.at >= at && x.end <= at + said.length && priced[i] !== null && !backwards[i] && own(x));
    if (g.priced && !g.bad && whole && heard.price !== "" && read.form.price === heard.price && !heard.several && !heard.another && named(name) && !spoils(name) && !forSoMuch(read.left) && exact(said, allBackwards)) items.push({ ...read, form: { ...read.form, name }, said, bare: heard.bare, at, key: keyOf(name) });
    else left.push({ at, text: said });
  }
  // "Pipe 110, elbow 90 rupees": beside prices with a money word a bare number may be a size. Alone in the box it is asked by itself.
  const money = items.some((x) => !x.bare);
  // one name with two prices or two counts, or again in a part with a number that is not clear: which one is meant cannot be said
  const same = (x: (typeof items)[number]) => items.every((y) => y.key !== x.key || (y.form.price === x.form.price && y.form.count === x.form.count && y.form.stock === x.form.stock && y.form.colours.join() === x.form.colours.join()));
  // "Sugar 357 rupees, belt and sugar 1076 rupees": one name inside a joined one
  const joined = (key: string) => key.split(/ (?:and|మరియు|और|ಮತ್ತು) /);
  const mixedUp = (x: (typeof items)[number]) => items.some((y) => y.key !== x.key && ((joined(y.key).length > 1 && joined(y.key).includes(x.key)) || (joined(x.key).length > 1 && joined(x.key).includes(y.key))));
  const drop = (x: (typeof items)[number]) => left.push({ at: x.at, text: x.said });
  let sure = items.filter((x) => (money && x.bare) || !same(x) || mixedUp(x) ? (drop(x), false) : true);
  for (let n = -1; n !== sure.length; ) {
    n = sure.length;
    // (what is left between the products that are sure, up to a full stop: "salt | and pepper 305 to 320 rupees" is one part)
    let rest = text;
    for (const x of sure) rest = `${rest.slice(0, x.at)}${"\n".repeat(x.said.length)}${rest.slice(x.at + x.said.length)}`;
    const unclear = rest.split(/[\n;|।!?]|\.(?!\s*\d)/).map(wordsIn).filter((w) => w.some((x) => x.number)).map((w) => ` ${w.map((x) => x.key).join(" ")} `);
    sure = sure.filter((x) => (unclear.some((u) => u.includes(` ${x.key} `)) ? (drop(x), false) : true));
  }
  sure.splice(MAX_SAID).forEach(drop);
  left.sort((a, b) => a.at - b.at);
  const words = left.map((x) => x.text).filter((x) => /[\p{L}\p{N}]/u.test(x));
  return { items: sure.map(({ form, left: l, fullName, said }) => ({ form, left: l, fullName, said })), left: words, again: words };
}

/** Exactly "name, one price, known details" (or, price first, "price, name"): no word of another product between a name and its price, or behind it. */
function exact(said: string, backwards: boolean): boolean {
  const heard = priceIn(said);
  if (heard.from === null || heard.to === null || heard.amounts.length !== 1) return false;
  const front = said.slice(0, heard.from);
  const n = countIn(said, heard); // ("900 ರೂಪಾಯಿ 3 ಇದೆ": seen only beside its money word)
  const back = (n && n.at >= heard.to ? said.slice(0, n.at) + " ".repeat(n.end - n.at) + said.slice(n.end) : said).slice(heard.to);
  const parts = (backwards ? back : front).split(/[;|।!?\n]|,(?!\d)|(?<!\d),|\.(?!\d)/).filter((x) => /[\p{L}\p{N}]/u.test(x));
  if (parts.filter((x) => !detail(x)).length !== 1) return false;
  if (backwards) return front.trim() === "" && (n === null || n.at < heard.to) && countIn(back, { from: null, to: null }) === null && noStockIn(back) === null;
  if (countIn(front, { from: null, to: null }) || noStockIn(front) || wordsIn(front).some((w) => w.turns)) return false;
  // "60 rupees a kilo, red, 3 in stock"
  const rest = wordsIn(back);
  const from = rest.findIndex((w) => w.letters && !w.closes);
  return from < 0 ? !rest.some((w) => w.number) : !rest.slice(0, from).some((w) => w.number && !detail(back)) && detail(back.slice(rest.slice(0, from).some((w) => w.number) ? 0 : rest[from].at));
}

/** It starts with a number that belongs to nothing known: "371 M8 bolt", "90 rice" (not "3 pieces"). */
const lone = (words: ReturnType<typeof wordsIn>): boolean => Boolean(words[0]?.number && (!words[1]?.closes || words[2]?.number));
const colour = (t: string): boolean => wordsIn(t).length === 1 && COLOUR.has(wordsIn(t)[0].key);
const named = (name: string): boolean => wordsIn(name).some((w) => w.letters && w.key.length > 1 && !w.number && !w.turns && !w.closes && !NO_NAME.has(w.key) && !PRAISE.has(w.key) && !COLOUR.has(w.key));
/** A piece with a number and, behind it, words that may be the start of another name. */
function endsInName(t: string): boolean {
  const to = priceIn(t).to ?? wordsIn(t).findLast((w) => w.number)?.end;
  if (to === undefined) return false;
  const rest = t.slice(to);
  const from = wordsIn(rest).find((w) => w.letters && !w.closes);
  return from !== undefined && !detail(rest) && named(rest.slice(from.at));
}
/** Only a colour, a stock count or a describing word: it belongs to the product before it. */
function detail(t: string): boolean {
  if (priceIn(t).amounts.length > 0 && !priceIn(t).bare) return false;
  const spans = [countIn(t, { from: null, to: null }), noStockIn(t)];
  const rest = spans.reduce((x, m) => (m ? x.slice(0, m.at) + " ".repeat(m.end - m.at) + x.slice(m.end) : x), t).replace(/few left|only a few|made to order|on order|in stock|available/gi, (x) => " ".repeat(x.length));
  return wordsIn(rest).every((w) => (w.letters ? (w.describes && !w.turns) || LITTLE.has(w.key) || PRAISE.has(w.key) || COLOUR.has(w.key) : !w.number));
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
    for (const [k, w] of words.filter((x) => x.at >= end).entries()) {
      if (k === 0 && /^(?:का|की|के)$/.test(w.key) && /^(?:है|हैं)$/.test(words[words.indexOf(w) + 1]?.key ?? "")) continue; // "900 रुपये की है"
      if (!w.closes || w.key === "for") break;
      end = w.end;
    }
    if (i === n - 1) end = t.length;
    const own = t.slice(at, end);
    const first = wordsIn(own)[0];
    const mine = heard.amounts[i].from - at;
    if (i > 0 && first && (MORE.test(first.key) || extra(first, 0, wordsIn(own)) || KIND.test(first.key))) return [s]; // "Shirt 500 rupees with tie 600 rupees"
    if ((i === 0 && !named(own.slice(0, mine))) || wordsIn(own).some((w, k, all) => extra(w, k, all) || KIND.test(w.key))) return [s]; // (every price may stand before its name)
    if (!first || !first.letters || first.number || first.turns || mine <= 0 || countIn(own.slice(0, mine), { from: null, to: null }) || noStockIn(own.slice(0, mine))) return [s];
    out.push({ at: s.at + at + own.length - own.trimStart().length, end: s.at + at + own.trimEnd().length, by: i === 0 ? s.by : "run" });
    at = end;
  }
  // "Rice 60 rupees dal 90 rupees sugar": the words behind the last price may show that every price stands before its name
  const last = out[out.length - 1];
  const behind = t.slice(heard.amounts[n - 1].to, last.end - s.at);
  const rest = wordsIn(behind).find((w) => !w.closes);
  if (rest && !detail(behind.slice(rest.at))) return [s];
  // "Saree 800 rupees red dhoti 300 rupees": whose colour is it?
  const starts = out.map((x) => COLOUR.has(wordsIn(t.slice(x.at - s.at, x.end - s.at))[0]?.key ?? ""));
  if (starts.some(Boolean) && !starts[0]) return [s];
  return out;
}
