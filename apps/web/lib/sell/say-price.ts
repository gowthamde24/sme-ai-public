/**
 * THE PRICE IN A SPOKEN SENTENCE (English, Telugu, Hindi, Kannada), by closed words only: no model, nothing sent anywhere. A wrong price is told to customers, so the rule is: the WHOLE amount is understood, or none is.
 * A number counts as a price only beside a money word ("420 రూపాయలు", "रु. 420", "₹420", "420/-") or after a price word ("ధర 420", "कीमत 420"). Two different prices, a range, or a number word that is not known here
 * ("इकतालीस सौ", "ఇరవైఐదు వందలు") give no price: the sheet then asks for it.
 */

/** Digits of the four scripts as 0-9; every character keeps its place. */
export const asciiDigits = (s: string): string => s.replace(/[౦-౯०-९೦-೯]/g, (c) => String((c.charCodeAt(0) & 0xf) - 6));

const words = (rows: string): Map<string, number> => new Map(rows.trim().split("\n").flatMap((r) => { const [n, ...w] = r.trim().split(/\s+/); return w.map((x) => [key(x), Number(n)] as const); }));
/** One spelling per word: no nukta, no joiners, chandrabindu as anusvara, lower case. */
function key(w: string): string {
  return w.normalize("NFC").toLowerCase().replace(/[\u093c\u0cbc\u200c\u200d]/g, "").replace(/ँ/g, "ं");
}

const SMALL = words(`
1 one ఒకటి ఒక एक ಒಂದು
2 two రెండు दो ಎರಡು
3 three మూడు तीन ಮೂರು
4 four నాలుగు चार ನಾಲ್ಕು
5 five ఐదు అయిదు पांच ಐದು
6 six ఆరు छह छः छे ಆರು
7 seven ఏడు सात ಏಳು
8 eight ఎనిమిది आठ ಎಂಟು
9 nine తొమ్మిది नौ ಒಂಬತ್ತು
10 ten పది दस ಹತ್ತು
11 eleven పదకొండు ग्यारह ಹನ್ನೊಂದು
12 twelve పన్నెండు बारह ಹನ್ನೆರಡು
13 thirteen పదమూడు तेरह ಹದಿಮೂರು
14 fourteen పద్నాలుగు चौदह ಹದಿನಾಲ್ಕು
15 fifteen పదిహేను पंद्रह पन्द्रह ಹದಿನೈದು
16 sixteen పదహారు सोलह ಹದಿನಾರು
17 seventeen పదిహేడు सत्रह ಹದಿನೇಳು
18 eighteen పద్దెనిమిది పద్ధెనిమిది अठारह ಹದಿನೆಂಟು
19 nineteen పంతొమ్మిది उन्नीस ಹತ್ತೊಂಬತ್ತು
20 twenty ఇరవై बीस ಇಪ್ಪತ್ತು
25 पच्चीस ಇಪ್ಪತ್ತೈದು
30 thirty ముప్పై तीस ಮೂವತ್ತು
40 forty నలభై चालीस ನಲವತ್ತು
50 fifty యాభై पचास ಐವತ್ತು
60 sixty అరవై साठ ಅರವತ್ತು
70 seventy డెబ్బై డెబ్భై सत्तर ಎಪ್ಪತ್ತು
75 पचहत्तर ಎಪ್ಪತ್ತೈದು
80 eighty ఎనభై अस्सी ಎಂಬತ್ತು
90 ninety తొంభై नब्बे ತೊಂಬತ್ತು
`);
const TIMES = words(`
100 hundred వందల వందలు వంద सौ ನೂರು ನೂರ
1000 thousand k వేల వేలు हजार ಸಾವಿರ ಸಾವಿರದ
100000 lakh lakhs lac lacs లక్ష లక్షల లక్షలు लाख ಲಕ್ಷ ಲಕ್ಷದ
`);
/** A whole amount in one word, which nothing counts: "వెయ్యి" (1,000), "ಐನೂರು" (500). */
const ALONE = words(`
100 వంద నూట
1000 వెయ్యి
200 ಇನ್ನೂರು ಇನ್ನೂರ
300 ಮುನ್ನೂರು ಮುನ್ನೂರ
400 ನಾನೂರು ನಾನೂರ ನಾಲ್ಕುನೂರು
500 ಐನೂರು ಐನೂರ
600 ಆರುನೂರು ಆರುನೂರ ಆರ್ನೂರು
700 ಏಳುನೂರು ಏಳುನೂರ ಏಳ್ನೂರು
800 ಎಂಟುನೂರು ಎಂಟುನೂರ ಎಂಟ್ನೂರು
900 ಒಂಬೈನೂರು ಒಂಬೈನೂರ ಒಂಬತ್ತುನೂರು
`);
/** Hindi's halves change the count that follows: "साढ़े पांच सौ" = 550, "सवा दो सौ" = 225, "पौने दो सौ" = 175. */
const SHIFT = words(`
0.5 साढे
0.25 सवा
-0.25 पौने
`);
const FIXED = words(`
1.5 डेढ
2.5 ढाई
`);
const MONEY = /^(?:₹|rs|inr|rupees?|rupaye|rupay|rupaiya|rupayalu|\/-|రూ|రూపాయ\S*|రూపీస్|रु|रू|रुपय\S*|रुपए|रुपया|रूपय\S*|रूपए|ರೂ|ರೂಪಾಯಿ\S*|ರೂಪಾಯ್)$/;
const SIGN = /^(?:₹|rs|inr|రూ|रु|रू|ರೂ)$/;
/** What makes the number before it a count, not an amount. */
const COUNTED = /^(?:in|stock|pieces?|pcs|పీస్\S*|పీసులు|స్టాక్|ఉన్నాయి|पीस|नग|स्टॉक|स्टाक|ಪೀಸ್\S*|ಸ್ಟಾಕ್|ಇವೆ)$/;
const PRICE = /^(?:price|rate|cost|costs|mrp|ధర|రేటు|రేట్|कीमत|दाम|भाव|रेट|ಬೆಲೆ|ದರ|ರೇಟ್)$/;
const JOIN = new Set(["and", "और", "ಮತ್ತು"].map(key));
/** Between two numbers these make a range ("400 to 450", "400 నుంచి 450"). */
const RANGE = new Set(["-", "–", "—", "to", "or", "నుంచి", "నుండి", "లేదా", "से", "या", "ರಿಂದ", "ಅಥವಾ"].map(key));

type Tok = { text: string; key: string; at: number; end: number; num: number | null };
const TOKEN = /\d[\d,]*\d(?:\.\d+)?|\d(?:\.\d+)?|\/-|[\p{L}\p{M}\u200c\u200d]+|\S/gu;
const NUMBER = /^(?:\d+|\d{1,3}(?:,\d{2,3})*,\d{3})(?:\.\d+)?$/;
const isWordNumber = (t: Tok | undefined): boolean => t !== undefined && t.num === null && (SMALL.has(t.key) || TIMES.has(t.key) || ALONE.has(t.key) || SHIFT.has(t.key) || FIXED.has(t.key) || fused(t.key) !== null);
const isNumber = (t: Tok | undefined): boolean => t !== undefined && (t.num !== null || isWordNumber(t));
/** "ఐదువందల", "రెండువేలు": the count and the hundred written as one word. */
function fused(k: string): [number, number] | null {
  for (const [w, times] of TIMES) if (k.length > w.length && w.length > 1 && k.endsWith(w)) {
    const n = SMALL.get(k.slice(0, -w.length));
    if (n !== undefined) return [n, times];
  }
  return null;
}

function tokensOf(text: string): Tok[] {
  const out: Tok[] = [];
  for (const m of text.matchAll(TOKEN)) {
    const at = m.index;
    // a number that is part of a word ("M8", "40s") is not an amount; "850rs" and "5k" are
    const glued = /[\p{L}\p{M}]$/u.exec(text.slice(0, at)) !== null && !MONEY.test(out[out.length - 1]?.key ?? "");
    out.push({ text: m[0], key: key(m[0]), at, end: at + m[0].length, num: NUMBER.test(m[0]) && !glued ? Number(m[0].replace(/,/g, "")) : null });
  }
  return out.map((t, i) => {
    const next = out[i + 1];
    return t.num !== null && next && next.at === t.end && /^[\p{L}\p{M}]/u.test(next.text) && !MONEY.test(next.key) && !TIMES.has(next.key) ? { ...t, num: null } : t;
  });
}

/** The value of a run of number words and digits read from left to right, or null when it does not make ONE amount. */
function valueOf(run: readonly Tok[]): number | null {
  if (run.length === 1 && run[0].num !== null) return run[0].num;
  let total = 0;
  let last = Infinity; // each part is smaller than the one before: thousands, then hundreds, then the rest
  let i = 0;
  while (i < run.length) {
    if (JOIN.has(run[i].key)) {
      i++;
      if (i >= run.length) return null;
      continue;
    }
    const alone = ALONE.get(run[i].key);
    const both = fused(run[i].key);
    let count: number;
    let times = 1;
    if (both) {
      [count, times] = both;
      i++;
    } else if (alone !== undefined) {
      count = 1;
      times = alone;
      i++;
      if (run[i] && TIMES.has(run[i].key) && !ALONE.has(run[i].key)) return null; // "ಐನೂರು ಸಾವಿರ"
    } else {
      const shift = SHIFT.get(run[i].key);
      if (shift !== undefined) i++;
      if (!run[i]) return null;
      const n = run[i].num ?? SMALL.get(run[i].key) ?? FIXED.get(run[i].key);
      if (n !== undefined) {
        count = n + (shift ?? 0);
        const word = run[i].num === null;
        i++;
        // "twenty five", "ఇరవై ఐదు"
        const unit = run[i] && run[i].num === null ? SMALL.get(run[i].key) : undefined;
        if (word && n >= 20 && n % 10 === 0 && shift === undefined && unit !== undefined && unit < 10) {
          count += unit;
          i++;
        }
      } else if (shift === 0.25) count = 1.25; // "सवा सौ" = 125
      else return null; // a bare "सौ" or "ಸಾವಿರ": the count before it may be a word we do not know
      const by = run[i] ? TIMES.get(run[i].key) : undefined;
      if (by !== undefined) {
        times = by;
        i++;
      } else if (count !== Math.trunc(count)) return null;
    }
    const part = count * times;
    // the last part has no multiplier and stays below the one before it ("2 వేల 500"); nothing may follow it
    const step = times;
    if (part >= last || (step === 1 && i < run.length)) return null;
    total += part;
    last = step;
  }
  return Number.isFinite(total) && total > 0 ? Math.round(total * 100) / 100 : null;
}

export type Heard = { /** whole amount as digits ("8500", "12.50"), "" when none was understood for sure */ price: string; /** where the money part starts and ends in the text; null = there is none */ from: number | null; to: number | null };

export function priceIn(raw: string): Heard {
  const text = asciiDigits(raw);
  const toks = tokensOf(text);
  const found = new Map<number, { value: number | null; from: number; to: number }>(); // by the last token of the amount: "ధర 420 రూపాయలు" is one amount
  const add = (b: number, value: number | null, from: number, to: number) => {
    const old = found.get(b);
    found.set(b, old ? { value: old.value === value ? value : null, from: Math.min(old.from, from), to: Math.max(old.to, to) } : { value, from, to });
  };
  const inRun = (t: Tok | undefined) => isNumber(t) || (t !== undefined && JOIN.has(t.key));
  toks.forEach((t, i) => {
    const money = MONEY.test(t.key);
    if (!money && !PRICE.test(t.key)) return;
    const dot = toks[i + 1]?.text === "." && toks[i + 1].at === t.end; // "Rs. 420", "రూ. 420"
    // the amount BEFORE a money word
    let b = i - 1;
    // "putty 20 ₹850": the sign belongs to the number behind it. "20 rs 850" can be either, so it asks; "850 rs 4 in stock" cannot.
    const next = toks[i + 1 + (dot ? 1 : 0)];
    const sign = money && SIGN.test(t.key) && isNumber(toks[b]) && next !== undefined && next.num !== null && !COUNTED.test(toks[toks.indexOf(next) + 1]?.key ?? "");
    const leads = sign && (t.key === "₹" || dot || next.at === t.end);
    if (sign && !leads) return add(toks.indexOf(next), null, toks[b].at, next.end);
    if (money && isNumber(toks[b]) && !leads) {
      let a = b;
      while (a > 0 && inRun(toks[a - 1]) && !(toks[a].num !== null && toks[a - 1].num !== null)) a--;
      while (a < b && JOIN.has(toks[a].key)) a++;
      let value = valueOf(toks.slice(a, b + 1));
      const before = toks[a - 1];
      if (before) {
        // "1 500 rupees": one number with a space in it, or two numbers? Ask.
        if (before.num !== null && toks[a].num !== null && /^\d{3}$/.test(toks[a].text) && before.num < 1000) value = null;
        if (RANGE.has(before.key) && isNumber(toks[a - 2])) value = null;
        // a hundred or a thousand just before, cut off by a word we do not know: the amount is longer than what was read
        if ([before, toks[a - 2]].some((x) => x !== undefined && x.num === null && (TIMES.has(x.key) || ALONE.has(x.key) || fused(x.key) !== null))) value = null;
        if (toks[b].num === null && looksLikeNumber(before.key)) value = null;
      }
      add(b, value, toks[a].at, t.end);
      return;
    }
    // the amount AFTER a money or a price word
    let a = i + 1 + (dot || toks[i + 1]?.text === ":" ? 1 : 0);
    if (PRICE.test(t.key) && toks[a] && MONEY.test(toks[a].key)) a += toks[a + 1]?.text === "." ? 2 : 1;
    if (!isNumber(toks[a])) return;
    b = a;
    while (inRun(toks[b + 1]) && !(toks[b].num !== null && toks[b + 1].num !== null)) b++;
    while (b > a && JOIN.has(toks[b].key)) b--;
    let value = valueOf(toks.slice(a, b + 1));
    const after = toks[b + 1];
    if (after && after.num !== null && (toks[b].num ?? 1000) < 1000 && /^\d{3}$/.test(after.text)) value = null;
    if (after && RANGE.has(after.key) && isNumber(toks[b + 2])) value = null;
    if (after && toks[b].num === null && looksLikeNumber(after.key)) value = null;
    add(b, value, t.at, MONEY.test(after?.key ?? "") ? after.end : toks[b].end);
  });
  const all = [...found.values()].sort((x, y) => x.from - y.from);
  if (all.length === 0) {
    // money was named, but its number is not known here: the name still ends where the number words start
    const m = toks.findIndex((t) => MONEY.test(t.key));
    if (m < 0) return { price: "", from: null, to: null };
    const start = toks.findIndex((t, i) => i < m && i >= m - 6 && isWordNumber(t));
    return { price: "", from: toks[start >= 0 ? start : m].at, to: toks[m].end };
  }
  const one = all.every((x) => x.value !== null && x.value === all[0].value) ? all[0].value : null;
  return { price: one === null ? "" : String(one), from: all[0].from, to: all[0].to };
}

/** The start of a number word this file may not know ("ಇಪ್ಪತ್ತಾರು", "ఇరవైఆరు"): what stands beside it is not the whole amount. */
const STEMS = ["ఇరవై", "ముప్పై", "నలభై", "యాభై", "అరవై", "డెబ్బ", "డెబ్భ", "ఎనభై", "తొంభై", "ಇಪ್ಪತ್", "ಮೂವತ್", "ನಲವತ್", "ಐವತ್", "ಅರವತ್", "ಎಪ್ಪತ್", "ಎಂಬತ್", "ತೊಂಬತ್", "ಹದಿ", "ಹನ್ನ"].map(key);
const looksLikeNumber = (k: string): boolean => STEMS.some((s) => k.startsWith(s));
