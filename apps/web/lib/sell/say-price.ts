import { asciiDigits } from "./digits";

/**
 * THE PRICE IN A SPOKEN SENTENCE (English, Telugu, Hindi, Kannada), by closed words only: no model, nothing sent anywhere. A wrong price is told to customers, so the rule is: the WHOLE amount is understood, or none is.
 * 1. A number counts as a price only beside a money word ("420 రూపాయలు", "रु. 420", "₹420", "420/-") or after a price word ("ధర 420", "कीमत 420").
 * 2. It counts only when EVERY other number and number-like word of the sentence is explained: a size with its unit ("20 kg"), a stock count ("4 in stock"), or a part of a code ("M8"). Anything left over gives no price.
 * 3. A correction ("no, 1500"), a limit ("under 500", "from 500"), a range or two different prices give no price.
 * No price means that the sheet asks "Price?". And a price that WAS heard is still only a question ("₹450. Is that the price?"): word lists are never complete, so nothing heard here counts until the owner says Yes or types it.
 */

/** One spelling per word: no nukta, no joiners, chandrabindu as anusvara, lower case. */
function key(w: string): string {
  return w.normalize("NFC").toLowerCase().replace(/[\u093c\u0cbc\u200c\u200d]/g, "").replace(/ँ/g, "ं");
}
const words = (rows: string): Map<string, number> => new Map(rows.trim().split("\n").flatMap((r) => { const [n, ...w] = r.trim().split(/\s+/); return w.map((x) => [key(x), Number(n)] as const); }));
const set = (list: string): Set<string> => new Set(list.trim().split(/\s+/).map(key));

const SMALL = words(`
1 one ఒకటి ఒక ఒక్క एक ಒಂದು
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
19 nineteen పంతొమ్మిది పందొమ్మిది उन्नीस ಹತ್ತೊಂಬತ್ತು
20 twenty ఇరవై ఇరువై बीस ಇಪ್ಪತ್ತು
21 इक्कीस
22 बाईस बाइस
23 तेईस तेइस
24 चौबीस
25 पच्चीस
26 छब्बीस
27 सत्ताईस सत्ताइस
28 अट्ठाईस अट्ठाइस अठ्ठाईस
29 उनतीस उन्तीस
30 thirty ముప్పై ముప్ఫై तीस ಮೂವತ್ತು ಮುವತ್ತು
31 इकतीस इकत्तीस
32 बत्तीस
33 तैंतीस तेंतीस
34 चौंतीस
35 पैंतीस
36 छत्तीस
37 सैंतीस
38 अड़तीस
39 उनतालीस उन्तालीस
40 forty fourty నలభై నలబై चालीस ನಲವತ್ತು ನಲ್ವತ್ತು
41 इकतालीस
42 बयालीस ब्यालीस
43 तैंतालीस तेंतालीस
44 चौवालीस चवालीस
45 पैंतालीस
46 छियालीस
47 सैंतालीस
48 अड़तालीस
49 उनचास उन्चास
50 fifty యాభై యాబై पचास ಐವತ್ತು
51 इक्यावन
52 बावन
53 तिरपन तिरेपन
54 चौवन
55 पचपन
56 छप्पन
57 सत्तावन
58 अट्ठावन अठावन
59 उनसठ
60 sixty అరవై అరవయ్ साठ ಅರವತ್ತು ಅರುವತ್ತು
61 इकसठ
62 बासठ
63 तिरसठ तिरेसठ
64 चौंसठ चौसठ
65 पैंसठ
66 छियासठ
67 सड़सठ
68 अड़सठ
69 उनहत्तर
70 seventy డెబ్బై డెబ్భై డెబై सत्तर ಎಪ್ಪತ್ತು
71 इकहत्तर
72 बहत्तर
73 तिहत्तर
74 चौहत्तर
75 पचहत्तर
76 छिहत्तर
77 सतहत्तर
78 अठहत्तर
79 उनासी उन्यासी
80 eighty ఎనభై ఎనబై अस्सी ಎಂಬತ್ತು ಎಂಭತ್ತು
81 इक्यासी
82 बयासी
83 तिरासी
84 चौरासी
85 पचासी
86 छियासी
87 सत्तासी सतासी
88 अट्ठासी अठासी
89 नवासी
90 ninety ninty తొంభై తొంబై नब्बे ತೊಂಬತ್ತು ತೊಂಭತ್ತು
91 इक्यानवे इक्यानबे
92 बानवे बानबे
93 तिरानवे तिरानबे
94 चौरानवे चौरानबे
95 पचानवे पंचानवे पंचानबे
96 छियानवे छियानबे
97 सत्तानवे सत्तानबे
98 अट्ठानवे अठानवे
99 निन्यानवे निन्यानबे
`);
const TIMES = words(`
100 hundred hundered వందల వందలు सौ सो ನೂರು ನೂರ
1000 thousand k వేల వేలు हजार ಸಾವಿರ ಸಾವಿರದ ಸಾವ್ರ ಸಾವ್ರದ
100000 lakh lakhs lac lacs లక్ష లక్షల లక్షలు लाख ಲಕ್ಷ ಲಕ್ಷದ
`);
/** An amount in one word, which nothing counts: [count, times], "వెయ్యి" (1,000), "ಐನೂರು" (500), "నాలుగొందలు" (400). */
const WHOLE = new Map<string, readonly [number, number]>();
for (const [k, n] of words(`
1 వంద వందా నూట
2 ಇನ್ನೂರು
3 ಮುನ್ನೂರು
4 ನಾನೂರು ನಾನ್ನೂರು
5 ಐನೂರು ಐನ್ನೂರು
6 ಆರ್ನೂರು
7 ಏಳ್ನೂರು
8 ಎಂಟ್ನೂರು
9 ಒಂಬೈನೂರು ಒಂಭೈನೂರು
`)) {
  WHOLE.set(k, [n, 100]);
  if (k.endsWith("ನೂರು")) WHOLE.set(k.slice(0, -1), [n, 100]); // "ಆರ್ನೂರ ಐವತ್ತು" = 650
}
for (const w of ["వెయ్యి", "వేయి"]) WHOLE.set(key(w), [1, 1000]);
/** Kannada says "a hundred" and "a thousand" with the bare word: "ನೂರ ಐವತ್ತು" = 150, "ಸಾವಿರದ ಐನೂರು" = 1,500. */
const BARE = set("ನೂರು ನೂರ ಸಾವಿರ ಸಾವಿರದ ಸಾವ್ರ ಸಾವ್ರದ");
/** Hindi's halves change the count that follows: "साढ़े पांच सौ" = 550, "सवा दो सौ" = 225, "पौने दो सौ" = 175. */
const SHIFT = words("0.5 साढे\n0.25 सवा\n-0.25 पौने");
/** One and a half, two and a half ... of a hundred, a thousand or a lakh. */
const FIXED = words("1.5 डेढ ಒಂದೂವರೆ\n2.5 ढाई ಎರಡೂವರೆ\n3.5 ಮೂರೂವರೆ\n4.5 ನಾಲ್ಕೂವರೆ\n5.5 ಐದೂವರೆ\n6.5 ಆರೂವರೆ\n7.5 ಏಳೂವರೆ\n8.5 ಎಂಟೂವರೆ\n9.5 ಒಂಬತ್ತೂವರೆ");
for (const [k, n] of [...SMALL]) {
  // Telugu, as it is spoken: "నాలుగు" -> "నాలుగొందలు" (400), "పదిహేనొందల" (1,500), "రెండేలు" (2,000), "రెండున్నర" (2.5)
  if (n < 20 && /[ుి]$/.test(k)) {
    const stem = k.slice(0, -1);
    for (const end of ["ొందల", "ొందలు"]) WHOLE.set(stem + end, [n, 100]);
    for (const end of ["ేల", "ేలు"]) WHOLE.set(stem + end, [n, 1000]);
    FIXED.set(`${stem}ున్నర`, n + 0.5);
  }
  // Kannada: "ಇಪ್ಪತ್ತು" + "ಐದು" -> "ಇಪ್ಪತ್ತೈದು" (25)
  if (n >= 20 && n % 10 === 0 && k.endsWith("ತ್ತು")) {
    const stem = k.slice(0, -1);
    ["ೊಂದು", "ೆರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ೈದು", "ಾರು", "ೇಳು", "ೆಂಟು", "ೊಂಬತ್ತು"].forEach((end, i) => SMALL.set(stem + end, n + i + 1));
    for (const [end, u] of [["ುಮೂರು", 3], ["ುನಾಲ್ಕು", 4]] as const) SMALL.set(stem + end, n + u);
  }
}
const KNOWN = [...SMALL.keys(), ...TIMES.keys(), ...WHOLE.keys(), ...FIXED.keys()].filter((w) => w.length > 1).sort((a, b) => b.length - a.length);
const isKnown = (k: string): boolean => SMALL.has(k) || TIMES.has(k) || WHOLE.has(k) || SHIFT.has(k) || FIXED.has(k);
/** Several number words written as one: "ఐదువందల", "నూటయాభై", "ఇరవైఐదు" -> its parts, or null. */
function partsOf(k: string): string[] | null {
  if (k === "") return [];
  for (const w of KNOWN) {
    if (!k.startsWith(w)) continue;
    const rest = partsOf(k.slice(w.length));
    if (rest) return [w, ...rest];
  }
  return null;
}

/** A word that looks like a number and is not known here ("పదిహేనున్నరొందల", "hazaar", "पैंसठ-सौ"): the sentence says an amount that was not understood. */
const LIKE = new RegExp(
  [
    "ొంద", "వందల", "వెయ్", "వేల", "నూట", "న్నర", "లక్ష(?!్)", "కోట్ల", "కోటి$", "సౌ$", "^(?:ఇరవ|ఇరువ|ముప్ప|ముప్ఫ|నలభ|నలబ|యాభ|యాబ|అరవై|అరవయ|డెబ్బ|డెబ్భ|డెబై|ఎనభ|ఎనబ|తొంభ|తొంబ|పదిహ|పదహ|పదమూ|పద్నా|పద్దె)",
    "सौ$", "हजार", "हज़ार", "लाख", "करोड", "^साढ", "^डेढ", "^ढाई",
    "ನೂರ", "ಸಾವಿರ", "ಲಕ್ಷ(?!್)", "ಕೋಟಿ", "ೂವರೆ", "ಸಾವ್ರ", "^(?:ಇಪ್ಪತ್|ಮೂವತ್|ಮುವತ್|ನಲವತ್|ನಲ್ವತ್|ಐವತ್|ಅರವತ್|ಅರುವತ್|ಎಪ್ಪತ್|ಎಂಬತ್|ಎಂಭತ್|ತೊಂಬತ್|ತೊಂಭತ್|ಹದಿ|ಹನ್ನ)",
    "hund", "thous", "lakh", "crore", "^(?:twent|thirt|fou?rt|fift|sixt|sevent|eight|ninet|nint)", "^haz+a+r", "^haj+a+r",
    // the same words written in Latin letters
    "^(?:ek|teen|char|chaar|panch|paanch|chhe|saat|aath|das|bees|chalis|chaalis|pachas|pachaas|saath|sattar|assi|nabbe|sau|dedh|dhai|sadhe|saadhe|sava|okati|rendu|moodu|nalugu|aidu|aaru|yedu|enimidi|tommidi|padi|iravai|muppai|nalabhai|yabhai|aravai|debbai|enabhai|tombhai|vanda|vandala|vandalu|veyyi|vela|velu|ondu|eradu|mooru|nalku|elu|entu|ombattu|hattu|ippattu|aivattu|nooru|nura|savira|saavira)$",
  ].join("|"),
  "u",
);
const MONEY = /^(?:₹|rs|inr|rupees?|rupaye|rupay|rupaiya|rupayalu|rupayi|rupai|\/-|రూ|రూపాయ\S*|రూపీస్|रु|रू|रुपय\S*|रुपए|रुपया|रूपय\S*|रूपए|ರೂ|ರೂಪಾಯಿ\S*|ರೂಪಾಯ್)$/;
const SIGN = /^(?:₹|rs|inr|రూ|रु|रू|ರೂ)$/;
/** What makes the number before it a count, not an amount. */
const COUNTED = /^(?:in|stock|pieces?|pcs|పీస్\S*|పీసులు|స్టాక్|ఉన్నాయి|पीस|नग|स्टॉक|स्टाक|ಪೀಸ್\S*|ಸ್ಟಾಕ್|ಇವೆ)$/;
const PRICE = /^(?:price|rate|cost|costs|mrp|ధర|రేటు|రేట్|ఎంఆర్ప[ిీ]|ఎమ్ఆర్ప[ిీ]|ఎమ్మార్ప[ిీ]|कीमत|दाम|भाव|रेट|एमआरप[ीि]|ಬೆಲೆ|ದರ|ರೇಟ್|ಎಂಆರ್ಪ[ಿೀ]|ಎಮ್ಆರ್ಪ[ಿೀ]|ಎಮ್ಮಾರ್ಪ[ಿೀ])$/;
const JOIN = set("and और ಮತ್ತು");
/** Between two numbers these make a range ("400 to 450", "400 నుంచి 450"). */
const RANGE = set("- – — to or నుంచి నుండి లేదా से या ರಿಂದ ಅಥವಾ");
/** A correction: the amount that was meant may be another one. */
const CORRECTION = set("no not nope nahi nahin kaadu kadu illa alla mean sorry wrong actually instead rather oops wait correction కాదు కాదండి లేదు వద్దు సారీ తప్పు नहीं नही नहि सॉरी गलत मत ಅಲ್ಲ ಅಲ್ಲಾ ಇಲ್ಲ ಬೇಡ ಸಾರಿ ತಪ್ಪು");
/** A limit or a guess, not the price: "under 500", "from 500", "500 నుంచి", "लगभग 500", "ಸುಮಾರು 500". */
const VAGUE = set(`maybe perhaps less more takkuva ekkuva under below above over from around about approx approximately roughly nearly almost starting starts start onwards upwards plus upto up within between minimum maximum min max than off discount
  నుంచి నుండి లోపు లోపల వరకు దాకా కన్నా సుమారు దాదాపు ఇంచుమించు మించి పైన పైగా కింద మొదలు తక్కువ ఎక్కువ కంటే తగ్గింపు से तक करीब लगभग तकरीबन शुरू नीचे ऊपर कम ज्यादा अधिक अंदर छूट ರಿಂದ ಸುಮಾರು ಒಳಗೆ ಒಳಗಡೆ ಕಡಿಮೆ ಹೆಚ್ಚು ಮೇಲೆ ಮೇಲ್ಪಟ್ಟು ಹತ್ತಿರ ಶುರು ವರೆಗೆ ವರೆಗು ತನಕ ರಿಯಾಯಿತಿ`);
/** The same words joined to the money word: "రూపాయలలోపు", "రూపాయలనుంచి", "ರೂಪಾಯಿವರೆಗೆ", "ರೂಪಾಯಿಯಿಂದ". */
const MONEY_FROM = /^(?:రూపాయ|रुपय|रुपए|रूपय|ರೂಪಾಯ)\S*(?:లోప|నుంచి|నుండి|వరక|దాకా|పైన|పైగా|కంటే|కన్నా|తగ్గ|तक|से|ವರೆಗ|ತನಕ|ಯಿಂದ|ಗಳಿಂದ|ೊಳಗ|ಒಳಗ|ಕ್ಕಿಂತ|ಮೇಲ)\S*$/;
/** Money that is not the price, wherever it stands in the sentence: an advance, an instalment, a discount, a saving, a tax, a limit. */
const OTHER_MONEY = new RegExp(
  "^(?:" +
    [
      "advances?|deposit|emis?|instal\\S*|sav(?:e|es|ed|ing|ings)|discounts?|off|cashback|gst|cgst|sgst|tax|taxes|limit|budget|loan|dues?|balance|booking amount|wastage|commission|udh?aa?r|majuri|maz?doori|kooli|tarugu",
      "అడ్వాన్స్\\S*|ఈఎంఐ\\S*|ఇఎంఐ\\S*|వాయిదా\\S*|డిస్కౌంట్\\S*|తగ్గింపు\\S*|ఆదా\\S*|జీఎస్టీ\\S*|జిఎస్టి\\S*|జీఎస్టి\\S*|పన్ను\\S*|లిమిట్\\S*|పరిమితి\\S*|డిపాజిట్\\S*|బాకీ\\S*|తరుగు\\S*|వేస్టేజ్\\S*|మజూర[ిీ]\\S*|కూలీ|కమీషన్|కమిషన్|ఉద్దెర|అప్పు\\S*",
      "एडवांस|एडवान्स|अग्रिम|ईएमआई|इएमआई|किस्त\\S*|किश्त\\S*|डिस्काउंट|छूट|बचत|बचाओ|बचाएं|बचेंगे|जीएसटी|टैक्स|लिमिट|सीमा|जमा|बकाया|वेस्टेज|मजदूरी|मजूरी|कमीशन|उधार",
      "ಅಡ್ವಾನ್ಸ್\\S*|ಮುಂಗಡ\\S*|ಇಎಂಐ\\S*|ಕಂತು\\S*|ಡಿಸ್ಕೌಂಟ್\\S*|ರಿಯಾಯಿತಿ\\S*|ಉಳಿತಾಯ\\S*|ಉಳಿಸ\\S*|ಜಿಎಸ್ಟಿ\\S*|ತೆರಿಗೆ\\S*|ಲಿಮಿಟ್\\S*|ಮಿತಿ\\S*|ಠೇವಣಿ\\S*|ಬಾಕಿ\\S*|ವೇಸ್ಟೇಜ್|ಮಜೂರಿ\\S*|ಕೂಲಿ\\S*|ಕಮಿಷನ್|ಕಮಿಶನ್|ಸಾಲ|ಉದರಿ",
    ].join("|") +
    ")$",
);
/** Making, labour and credit are other money only right before an amount or "charge": "making 200", "labour charge"; not "Candle making course 3000", "Credit card holder 200". */
const WORK = /^(?:making|labou?r|credit|మేకింగ్|లేబర్|क्रेडिट|मेकिंग|लेबर|ಮೇಕಿಂಗ್|ಲೇಬರ್)$/;
export const workMoney = (toks: readonly { key: string }[], i: number): boolean => {
  if (!WORK.test(toks[i].key)) return false;
  let j = i + 1;
  while (toks[j] && /^(?:[:,=–-]|is|only|for|about)$/.test(toks[j].key)) j++;
  const next = toks[j]?.key ?? "";
  return /^\d/.test(next) || isKnown(next) || MONEY.test(next) || PRICE.test(next) || /^(?:charge|ఛార్జ|చార్జ|चार्ज|ಚಾರ್ಜ್)/.test(next);
};
/** What the shop itself paid or earns: never a price, and customers must never hear it. */
const OWN_MONEY = new RegExp(
  "^(?:" +
    [
      "buy|buying|bought|purchas\\S*|procur\\S*|profits?|margins?|landing|invest\\S*|loss|paid|kharid\\S*|khareed\\S*|munafa|laabh|labham|laabham|laabha|labha|laagat|lagat|konn?a|konnadi|konnaru|konnanu|konugolu|asalu|asal|kondiddu|kondu|konnadh?i|labh?am|baying|brought|prophets?|cost(?:ed|ing)|suppliers?|factory|th?e(?:cc?h){1,2}in\\S*|padindi|padutundi|padtundi|pad(?:ta|ti|te)|liya|laya|laye|vasth?undi|th?andid?du|came|vendors?|invoice|khare+d\\S*|th?ee?su?kunn\\S*|vach{1,2}h?indi|mil(?:a|i|ta|ti|te)|th?agond\\S*|sigutt\\S*|barutt\\S*",
      "కొన్న\\S*|కొను\\S*|కొని\\S*|ఖరీదు\\S*|లాభ\\S*|మార్జిన్\\S*|ప్రాఫిట్\\S*|నష్ట\\S*|పెట్టుబడి\\S*|అసలు|తెచ్చ\\S*|తెస్త\\S*|సప్లయ\\S*|సప్లై\\S*|ఫ్యాక్టరీ\\S*|కాస్టింగ్|పడింది|పడుతుంది|పడుద్ది|వస్తుంది|వస్తది|వచ్చింది|వచ్చేది|పడేది|తీసుకున్న\\S*|తీసుకొచ్చ\\S*|తీసుకువచ్చ\\S*",
      "खरीद\\S*|मुनाफ\\S*|लाभ|फायदा|फायदे|मार्जिन|प्रॉफिट|लागत|नुकसान|असली|असल|लाया|लाये|लाए|लाते|लाता|लिया|आती|आता|आते|आयी|आया|पडत[ाीे]|पडा|पडी|सप्लायर\\S*|फैक्ट्री|फैक्टरी|कॉस्टिंग|मिलत[ाीे]|मिला|मिली|मिले|मंगा[यईए]\\S*|बैठत[ाीे]|थी|था|थे",
      "ಖರೀದಿ\\S*|ಕೊಂಡ\\S*|ಕೊಳ್ಳು\\S*|ಲಾಭ\\S*|ಮಾರ್ಜಿನ್\\S*|ಪ್ರಾಫಿಟ್\\S*|ನಷ್ಟ\\S*|ಅಸಲು|ಅಸಲಿ|ತಂದಿ\\S*|ತಂದದ್\\S*|ತರುತ್ತ\\S*|ತರ್ತ\\S*|ಬರುತ್ತ\\S*|ಬರತ್ತ\\S*|ಬಂತು|ಬೀಳುತ್ತ\\S*|ಬಿತ್ತು|ಸಪ್ಲೈ\\S*|ಫ್ಯಾಕ್ಟರಿ\\S*|ಕಾಸ್ಟಿಂಗ್|ತಗೊಂಡ\\S*|ಸಿಗುತ್ತ\\S*|ಸಿಕ್ಕ\\S*",
    ].join("|") +
    ")$",
);
/** "costs me 300", "మాకు 300", "हमें 300", "ನಮಗೆ 300": what it costs the shop. ("call me", "ask us" say nothing of money.) */
const TO_US = set("me us maaku maku naaku naku humko hamko humein hamein mujhe mujhko namage namge nanage మాకు నాకు हमें हमे हमको मुझे मुझको ನಮಗೆ ನನಗೆ ನಂಗೆ");
const ASKED = set("call contact ask tell give show message whatsapp visit inform phone");
/** What it was before: "pehle 700, ab 500". */
const BEFORE = set("pehle pehele pahle pahale pahele phele modalu modlu mundu munupu before earlier previously formerly originally intakumundu intakumundhu indaaka indaka hinde గతంలో ఇదివరకు అప్పట్లో ముందు మునుపు పూర్వం ఇంతకుముందు ఒకప్పుడు पहले ಮೊದಲು ಮೊದ್ಲು ಮೊದಲಿನ ಮುಂಚೆ ಹಿಂದೆ");
const A_PRICE = "(?:prices?|rates?|cost|dhara|dhar|retu|daam|dam|kimat|keemat|bhaa?v|bele|dara|ధర\\S*|రేట\\S*|कीमत\\S*|दाम|भाव|रेट|ಬೆಲೆ\\S*|ದರ\\S*|ರೇಟ\\S*)";
/** The same in more than one word: "company rate", "old price", "we get it for", "आती है". */
const NOT_SALE = new RegExp(
  " (?:" +
    [
      `(?:my|our|base|source|bill|manufacturer|మా|हमारा|हमारी|हमारे|मेरा|मेरी|ನಮ್ಮ|ನನ್ನ|company|actual|original|market|asali|asli|కంపెనీ|కంపనీ|మార్కెట్|कंपनी|कम्पनी|मार्केट|बाजार|ಕಂಪನಿ|ಕಂಪೆನಿ|ಮಾರ್ಕೆಟ್|ಮಾರುಕಟ್ಟೆ) ${A_PRICE}`,
      `(?:old|previous|paa?tha|pata|puraa?n[aie]|hale|haleya|halaya|పాత|पुरान[ाीे]|ಹಳೆ|ಹಳೆಯ|ಹಳೇ) (?:${A_PRICE}|₹|rs|\\d\\S*)`,
      "(?:last|పోయిన|గత|पिछले|पिछला|पिछली|ಕಳೆದ) (?:month|year|week|time|నెల\\S*|వారం|సంవత్సరం|ఏడాది|महीने|महीना|साल|हफ्ते|बार|ತಿಂಗಳು|ವಾರ|ವರ್ಷ)",
      "com(?:e|es|ing) (?:to|for|at)",
      "(?:bot (?:for|it|at)|per chase)",
      "by (?:price|rate)",
      "(?:we|i) (?:get|got|take|took|bring|pay)",
      "(?:get|got|gets) (?:it|this|these|them|for|at|from)",
      "aa?(?:ta|ti|te|ya|yi) (?:hai|hain|he|tha|thi)",
      "(?:cost|coast|కాస్ట్|कॉस्ट|ಕಾಸ್ಟ್) price",
      "(?:my|our) cost",
    ].join("|") +
    ") ",
);
/** "costs my shop 300", "cost in Surat 300": with any other word between "cost" and the amount it may be what the shop pays. ("300 rupees is the cost, dal 90": the comma ends it.) */
const costsWhom = (toks: readonly { key: string }[], i: number): boolean => {
  const number = (k: string) => /^\d/.test(k) || isKnown(k) || LIKE.test(k);
  let back = i - 1;
  while (back >= 0 && !/^[,;.!?|।]$/.test(toks[back].key) && !number(toks[back].key)) back--;
  const after = back >= 0 && number(toks[back].key);
  let other = false;
  for (const { key: k } of toks.slice(i + 1)) {
    if (number(k)) return other;
    if (/^[;.!?|।]$/.test(k) || (after && k === ",")) return false;
    if (LETTER.test(k) && !MONEY.test(k) && !/^(?:is|only|about)$/.test(k)) other = true;
  }
  return false;
};
/** What the shop pays, earns or used to take is said in this text: no amount in it is sure to be the price. */
const notSale = (toks: readonly { key: string }[]): boolean =>
  toks.some((t, i) => /^(?:costs?|కాస్ట్|कॉस्ट|ಕಾಸ್ಟ್)$/.test(t.key) && costsWhom(toks, i)) ||
  toks.some((t, i) => OWN_MONEY.test(t.key) || BEFORE.has(t.key) || (TO_US.has(t.key) && !ASKED.has(toks[i - 1]?.key ?? "") && toks[i + 1]?.key !== "polo")) || NOT_SALE.test(` ${toks.map((t) => t.key).join(" ")} `);
export const notSaleIn = (text: string): boolean => notSale(tokensOf(asciiDigits(text)));
/** Words that tell what arrived ("కొత్త స్టాక్ వచ్చింది", "New sarees brought today") or what there is ("మాకు చీరలు ఉన్నాయి"). */
const ARRIVED = /^(?:came|brought|got|arriv\S*|here|have|coming|landed|వచ్చ(?!ే(?:ది|వి)$)\S*|వస్త\S*|తెచ్చ\S*|తీసుకొచ్చ\S*|తీసుకువచ్చ\S*|आ|आया|आयी|आई|आए|आये|आएग[ाीे]|आएंग[ेी]|आयेग[ाीे]|आ(?:ने|ता|ती|ते|नेवाल\S*)|लाया|लाए|लाये|मिला|मिली|मिले|मंगा[यईए]\S*|ಬಂತು|ಬಂದ\S*|ಬರುತ್ತ\S*|ಬರತ್ತ\S*|ತಂದಿ\S*|vach{1,2}h?(?:es)?(?:indi|ayi)|vast(?:h)?undi|th?e(?:cc?h){1,2}in\S*|aa|aa?y[aie]|aa?yeg[aie]|laya|laye|bantu|band(?:id|iv)e|mila|mili)$/;
const GOODS = /^(?:new|fresh|stocks?|maal|mal|kott?ha|naya|nayi|naye|hosa|కొత్త|స్టాక్\S*|సరుకు\S*|నయా|नया|नई|नयी|नये|नए|माल|स्टॉक|स्टाक|ಹೊಸ|ಮಾಲು|ಸ್ಟಾಕ್\S*|ಸರಕು)$/;
const THERE_IS = /^(?:ఉంది|ఉన్నాయి|undi|unnayi|unnai|hain?|हैं|है|ಇದೆ|ಇವೆ|ide|ive)$/;
const O_CLOCK = /^(?:am|pm|clock|baje|gantala?|gante|గంట\S*|बजे|ಗಂಟೆ\S*)$/;
const NOBODY = set("it this that these those they them was were at for to is are avi ivi idi adi ye yeh vo అవి ఇవి ఇది అది ये यह वो वह ಇವು ಅವು ಇದು ಅದು");
/** The point of "Rs." and "No." ends no sentence. */
const SENTENCE = /(?<!(?:^|[^\p{L}\p{M}])(?:rs|no|mr|dr|రూ|रु|रू|ರೂ))\.(?!\d)|[;:|।!?\n]/giu;
/**
 * The sentences that only tell what arrived or when to come: they hold no amount, and they say nothing of the prices behind them. Every other sentence without an amount may be a heading ("Buying price:", "మాకు:", "Before:"), and then nothing is read.
 * So it counts only when: no price word and no other word of the shop's own money is in it, it names goods or a time, and the next sentence starts with a name of its own (not "Shirt came. 300 rupees").
 */
export function newsIn(raw: string): { at: number; end: number }[] {
  const text = asciiDigits(raw);
  const out: { at: number; end: number }[] = [];
  let from = 0;
  for (const m of text.matchAll(SENTENCE)) {
    const at = from;
    from = m.index + m[0].length;
    const toks = tokensOf(text.slice(at, m.index));
    const goods = toks.some((t) => GOODS.test(t.key));
    // goods and an arrival word is news even without a buying word in it ("New stock has arrived", "नया माल है"): otherwise the sentence would become the item's name
    const told = goods && toks.some((t) => ARRIVED.test(t.key) || THERE_IS.test(t.key));
    if (toks.length === 0 || (!told && !notSale(toks)) || toks.some((t) => MONEY.test(t.key) || PRICE.test(t.key) || new RegExp(`^${A_PRICE}$`).test(t.key)) || /^(?:for|at|to)$/.test(toks[toks.length - 1].key)) continue;
    const clock = toks.some((t) => O_CLOCK.test(t.key));
    if (!clock && toks.some((t) => isNumber(t) || LIKE.test(t.key))) continue;
    const have = toks.some((t) => THERE_IS.test(t.key)) && toks.some((t) => isWord(t) && !TO_US.has(t.key) && !THERE_IS.test(t.key) && !NOBODY.has(t.key));
    const rest = toks.filter((t) => !(goods && ARRIVED.test(t.key)) && !((goods || have) && TO_US.has(t.key)) && !(clock && BEFORE.has(t.key)));
    if (notSale(rest)) continue;
    const next = tokensOf(text.slice(from));
    const amount = next.findIndex((t) => isNumber(t) || MONEY.test(t.key) || PRICE.test(t.key));
    if (amount < 0 || !next.slice(0, amount).some((t) => isWord(t) && t.key.length > 1 && !NOBODY.has(t.key) && !TO_US.has(t.key) && !CLOSES.has(t.key) && !VAGUE.has(t.key))) continue;
    out.push({ at, end: m.index });
  }
  return out;
}
/** The text without them; every character keeps its place. */
export const withoutNews = (raw: string): string => newsIn(raw).reduce((x, n) => x.slice(0, n.at) + " ".repeat(n.end + 1 - n.at) + x.slice(n.end + 1), raw);
/** A price for a time, not for the thing: "per month", "నెలకి", "महीने का", "ದಿನಕ್ಕೆ". */
const EVERY = set("per a every each ప్రతి हर प्रति ಪ್ರತಿ");
const PERIOD = /^(?:minute|hour|day|week|month|year|నిమిషం|గంట|రోజు|వారం|నెల|మినట్|दिन|हफ्ते|हफ्ता|महीने|महीना|माह|साल|घंटे|घंटा|ದಿನ|ವಾರ|ತಿಂಗಳು|ವರ್ಷ|ಗಂಟೆ)$/;
const PERIODIC = /^(?:hourly|daily|weekly|monthly|yearly|annually|(?:నెల|రోజు|వారా|సంవత్సరా|గంట)\S*(?:కి|కు)|रोजाना|मासिक|(?:ದಿನ|ವಾರ|ತಿಂಗಳ|ವರ್ಷ|ಗಂಟೆ)\S*(?:ಗೆ|ಕ್ಕೆ))$/;
const OF = set("का के की में भर");
/** "5 పీసులకు", "10 ಕೆಜಿಗೆ": the price of so many */
const DATIVE = /(?:కి|కు|ಗೆ|ಕ್ಕೆ)$/;
const STOCK = set("stock స్టాక్ స్టాకు स्टॉक स्टाक ಸ್ಟಾಕ್");
/** Words that describe the product, so they do not start another one: "red and green", "pure silk", "model 25". */
const MODEL = set("model no number design code type మోడల్ డిజైన్ నంబర్ मॉडल डिजाइन नंबर ಮಾಡೆಲ್ ಡಿಸೈನ್ ನಂಬರ್");
const DESCRIBE = set(`the its it my our this in of with at brand colour color colours quality good best new fresh pure original big small large medium cotton silk plastic steel wood
  red green blue yellow white black pink orange purple brown gold golden silver cream maroon grey gray multi
  రంగు ఎరుపు ఆకుపచ్చ నీలం పసుపు తెలుపు నలుపు గులాబీ పెద్ద చిన్న కొత్త మంచి దీని रंग लाल हरा हरी नीला नीली पीला पीली सफेद काला काली गुलाबी बडा बडी छोटा छोटी नया नई अच्छा अच्छी इसकी इसका
  ಬಣ್ಣ ಕೆಂಪು ಹಸಿರು ನೀಲಿ ಹಳದಿ ಬಿಳಿ ಕಪ್ಪು ಗುಲಾಬಿ ದೊಡ್ಡ ಚಿಕ್ಕ ಹೊಸ ಒಳ್ಳೆಯ ಇದರ`);
/** A size, a weight, a time: the number before it is explained. */
const UNIT = new RegExp(
  "^(?:" +
    [
      "kgs?|kilos?|kilograms?|g|gms?|grams?|mg|l|ltrs?|lit(?:re|er)s?|ml|inch(?:es)?|feet|foot|ft|mm|cm|m|met(?:re|er)s?|yards?|gaj|sq|sqft|sqyd|acres?|cents?|pieces?|pcs|packs?|packets?|sets?|pairs?|dozens?|box(?:es)?|bags?|bottles?|rolls?|sheets?|tablets?|strips?|watts?|w|volts?|v|amps?|hp|gb|tb|mb|mah|ply|stars?|tons?|tonnes?|quintals?|burners?|seaters?|doors?|bhk|seats?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|am|pm",
      "కేజీ\\S*|కిలో\\S*|గ్రా\\S*|లీటర్\\S*|లీటరు|మీటర్\\S*|మీటరు|అంగుళ\\S*|ఇంచ్\\S*|ఇంచు\\S*|అడుగు\\S*|పీస్\\S*|పీసు\\S*|ప్యాకెట్\\S*|ప్యాకెట్లు|బస్తా\\S*|బాటిల్\\S*|సెట్\\S*|జత\\S*|డజన్\\S*|నిమిషా\\S*|గంట\\S*|రోజు\\S*|నెల\\S*|గజ\\S*",
      "किलो\\S*|केजी|ग्राम|लीटर|मीटर|इंच|फीट|फुट|पीस|नग|पैकेट|बोरी|बोरियां|बोतल|सेट|जोडी|दर्जन|मिनट|घंटे|घंटा|दिन|महीने|महीना|साल|गज",
      "ಕೆಜಿ|ಕೇಜಿ|ಕಿಲೋ\\S*|ಗ್ರಾಂ|ಗ್ರಾಮ್|ಲೀಟರ್\\S*|ಮೀಟರ್\\S*|ಇಂಚು?|ಅಡಿ|ಪೀಸ್\\S*|ಪ್ಯಾಕೆಟ್\\S*|ಚೀಲ\\S*|ಬಾಟಲ್\\S*|ಸೆಟ್\\S*|ಜೊತೆ|ಡಜನ್|ನಿಮಿಷ\\S*|ಗಂಟೆ\\S*|ದಿನ\\S*|ತಿಂಗಳು|ವರ್ಷ|ಗಜ\\S*",
    ].join("|") +
    ")$",
);
const SIZE = set("size సైజ్ సైజు साइज ಸೈಜ್ ಅಳತೆ");
/** What may follow an amount that no money word closes ("price 420 only"). Any other word may be the rest of a number that is not known here. */
const CLOSES = set("only each per a an is for మాత్రమే ఒక్కొక్కటి ఉంది सिर्फ केवल है प्रति ಮಾತ್ರ ಇದೆ");
/** Two amounts of ONE product, not two products. */
const SAME_ITEM = set("offer now was selling special discount net final ఆఫర్ ఇప్పుడు ऑफर अभी अब ಆಫರ್ ಈಗ");

/** How many there are, in the four languages: "4 in stock", "4 pieces in stock", "స్టాక్ 4", "4 ఉన్నాయి", "4 स्टॉक में", "4 ಸ್ಟಾಕ್ ಇದೆ". */
const PIECES = "(?:(?:pieces?|pcs|bags?|boxes|packets?|పీస్\\S*|పీసులు|బస్తాలు|పెట్టెలు|पीस|नग|बोरी|बोरियां|बोरियाँ|ಪೀಸ್\\S*|ಚೀಲ|ಚೀಲಗಳು)\\s+)?";
const COUNTS = [
  new RegExp(`(\\d[\\d,]*)\\s*${PIECES}(?:in stock|left\\b|స్టాక్|ఉన్నాయి|స్టాకు|स्टॉक|स्टाक|ಸ್ಟಾಕ್|ಇವೆ)(?!\\s*(?:में\\s*)?(?:లేదు|లేవు|नहीं|नही|ಇಲ್ಲ|no\\b|not\\b|nahi|ledu|illa))`, "i"), // ("90 स्टॉक नहीं" counts nothing)
  /(?<=(?:ರೂಪಾಯಿ|ರೂ)[\s,.]+)(\d{1,3})\s*ಇದೆ/, // "900 ರೂಪಾಯಿ 3 ಇದೆ"
  /(?:\bhave|(?<!\b(?:no|of)\s)\bstock|స్టాక్(?:\u200c?లో)?|स्टॉक(?: में)?|ಸ್ಟಾಕ್(?:\u200c?ನಲ್ಲಿ)?)\s+(\d[\d,]*)(?![\d.])/i,
];
/** The stock count (`money` = where the price stands: "in stock 850 rupees" is not a count of 850). */
export function countIn(text: string, money: { from: number | null; to: number | null }): { count: string; at: number; num: number; end: number } | null {
  for (const re of COUNTS) {
    const m = re.exec(text);
    if (!m) continue;
    const n = m.index + m[0].indexOf(m[1]);
    if (money.from === null || money.to === null || n < money.from || n >= money.to) return { count: m[1].replace(/,/g, ""), at: m.index, num: n, end: m.index + m[0].length };
  }
  return null;
}

type Tok = { text: string; key: string; at: number; end: number; num: number | null; /** a number inside a code or with its unit: "M8", "20kg" */ code: boolean };
const TOKEN = /\d[\d,]*\d(?:\.\d+)?|\d(?:\.\d+)?|\/-|[\p{L}\p{M}\u200c\u200d]+|\S/gu;
const NUMBER = /^(?:\d+|\d{1,3}(?:,\d{2,3})*,\d{3})(?:\.\d+)?$/;
const LETTER = /^[\p{L}\p{M}]/u;
const isNumber = (t: Tok | undefined): boolean => t !== undefined && (t.num !== null || isKnown(t.key));
const isWord = (t: Tok): boolean => LETTER.test(t.text);

function tokensOf(text: string): Tok[] {
  const raw = [...text.matchAll(TOKEN)].map((m) => ({ text: m[0], key: key(m[0]), at: m.index, end: m.index + m[0].length }));
  const out: Tok[] = [];
  raw.forEach((t, i) => {
    if (/^\d/.test(t.text)) {
      const prev = raw[i - 1];
      const next = raw[i + 1];
      // a number that is part of a word ("M8", "40s") is not an amount; "850rs" and "5k" are
      const before = prev !== undefined && prev.end === t.at && LETTER.test(prev.text) && !MONEY.test(prev.key) && !PRICE.test(prev.key);
      const behind = next !== undefined && next.at === t.end && LETTER.test(next.text) && !MONEY.test(next.key) && !TIMES.has(next.key);
      const latin = (x: string) => /^[a-z]+$/i.test(x);
      const code = (before && latin(prev.text)) || (behind && (latin(next.text) || UNIT.test(next.key)));
      out.push({ ...t, num: NUMBER.test(t.text) && !before && !behind ? Number(t.text.replace(/,/g, "")) : null, code });
      return;
    }
    const parts = isKnown(t.key) ? null : LETTER.test(t.text) ? partsOf(t.key) : null;
    if (parts && parts.length > 1) for (const p of parts) out.push({ ...t, key: p, num: null, code: false });
    else out.push({ ...t, num: null, code: false });
  });
  return out;
}

/** The value of a run of number words and digits read from left to right, or null when it does not make ONE amount. `sure`: nothing can stand before it ("ధర ...", the start of the sentence), so a bare "सौ" is 100. */
function valueOf(run: readonly Tok[], sure: boolean): number | null {
  if (run.some((t) => /\.\d{3}$/.test(t.text))) return null; // "1.500": 1,500 or one and a half?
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
    const whole = run[i].num === null ? WHOLE.get(run[i].key) : undefined;
    let count: number;
    let times = 1;
    if (whole) {
      [count, times] = whole;
      i++;
      if (run[i] && TIMES.has(run[i].key)) return null; // "ಐನೂರು ಸಾವಿರ"
    } else {
      const first = i === 0;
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
      else if (shift === undefined && ((first && sure && TIMES.has(run[i].key)) || BARE.has(run[i].key))) count = 1;
      else return null; // a bare "सौ" or "ಸಾವಿರ": the count before it may be a word we do not know
      const by = run[i] ? TIMES.get(run[i].key) : undefined;
      if (by !== undefined) {
        times = by;
        i++;
      } else if (count !== Math.trunc(count)) return null;
    }
    const part = count * times;
    // the last part has no multiplier and stays below the one before it ("2 వేల 500"); nothing may follow it
    if (part >= last || (times === 1 && i < run.length)) return null;
    total += part;
    last = times;
  }
  return Number.isFinite(total) && total > 0 ? Math.round(total * 100) / 100 : null;
}

/** "స్టాక్ లేదు", "no stock", "out of stock", "स्टॉक नहीं", "ಸ್ಟಾಕ್ ಇಲ್ಲ": there is none; where it is said, else null. */
export function noStockIn(text: string): { at: number; end: number } | null {
  const m = /\b(?:out of stock|(?:no|not in) stock|stock (?:no|not|nahi|ledu|illa))\b|(?:స్టాక్|స్టాకు)\s*(?:లేదు|లేవు)|(?:स्टॉक|स्टाक)(?: में)?\s*(?:नहीं|नही)|ಸ್ಟಾಕ್\s*ಇಲ್ಲ/i.exec(text);
  return m ? { at: m.index, end: m.index + m[0].length } : null;
}

export type Heard = {
  /** whole amount as digits ("8500", "12.50"), "" when none was understood for sure */
  price: string;
  /** where the money part starts and ends in the text; null = there is none */
  from: number | null;
  to: number | null;
  /** more than one product was named */
  several: boolean;
  /** a second name stands beside the one with the price: "Rice 60 kg, dal 120 rupees", "Rice 60 rupees and dal" */
  another: boolean;
  /** no money word was said ("Honda Activa 125"): the number may belong to the name after all */
  bare: boolean;
  /** every amount of money that was heard, in order: where its part starts and ends */
  amounts: readonly { from: number; to: number }[];
};
type Found = { value: number | null; from: number; to: number; a: number; b: number };

/** What each word of a sentence is, for ./say-many.ts, which takes several products apart: the same closed lists. */
export type Word = { at: number; end: number; letters: boolean; /** a number, or what looks like one */ number: boolean; /** says more about an amount or corrects it: "to", "under", "now", "no" */ turns: boolean; /** belongs to the amount before it: "each", "only", "kg" */ closes: boolean; /** describes the product: "red", "pure", "large" */ describes: boolean; key: string };
export const wordsIn = (text: string): Word[] =>
  tokensOf(asciiDigits(text)).map((t, i, all) => ({
    at: t.at,
    end: t.end,
    letters: isWord(t),
    number: isNumber(t) || LIKE.test(t.key) || /^\d/.test(t.text),
    turns: RANGE.has(t.key) || VAGUE.has(t.key) || SAME_ITEM.has(t.key) || (CORRECTION.has(t.key) && ![all[i - 1], all[i + 1], all[i + 2]].some((x) => x && STOCK.has(x.key))),
    closes: CLOSES.has(t.key) || EVERY.has(t.key) || UNIT.test(t.key),
    describes: DESCRIBE.has(t.key) || CLOSES.has(t.key) || STOCK.has(t.key),
    key: t.key,
  }));

export function priceIn(raw: string): Heard {
  const text = asciiDigits(raw).replace(/(?<=\p{L})-(?=\p{L})/gu, " "); // "twenty-five" (same length)
  const toks = tokensOf(text);
  const found = new Map<number, Found>(); // by the last token of the amount: "ధర 420 రూపాయలు" is one amount
  const add = (a: number, b: number, value: number | null, from: number, to: number) => {
    const old = found.get(b);
    found.set(b, old ? { value: old.value === value ? value : null, from: Math.min(old.from, from), to: Math.max(old.to, to), a: Math.min(old.a, a), b } : { value, from, to, a, b });
  };
  const inRun = (t: Tok | undefined) => isNumber(t) || (t !== undefined && JOIN.has(t.key));
  const twoDigits = (x: Tok, y: Tok) => x.num !== null && y.num !== null;
  toks.forEach((t, i) => {
    const money = MONEY.test(t.key);
    if (!money && !PRICE.test(t.key)) return;
    const dot = toks[i + 1]?.text === "." && toks[i + 1].at === t.end; // "Rs. 420", "రూ. 420"
    // the amount BEFORE a money word
    let b = i - 1;
    // "putty 20 ₹850": the sign belongs to the number behind it. "20 rs 850" can be either, so it asks; "850 rs 4 in stock" cannot.
    const n = i + 1 + (dot ? 1 : 0);
    const next = toks[n];
    const sign = money && SIGN.test(t.key) && isNumber(toks[b]) && next !== undefined && next.num !== null && !COUNTED.test(toks[n + 1]?.key ?? "");
    const leads = sign && (t.key === "₹" || dot || next.at === t.end);
    if (sign && !leads) return add(b, n, null, toks[b].at, next.end);
    if (money && isNumber(toks[b]) && !leads) {
      let a = b;
      while (a > 0 && inRun(toks[a - 1]) && !twoDigits(toks[a - 1], toks[a])) a--;
      while (a < b && JOIN.has(toks[a].key)) a++;
      const before = toks[a - 1];
      let said = valueOf(toks.slice(a, b + 1), before === undefined || PRICE.test(before.key));
      // "[a word we do not know] five rupees": it may be the rest of "thirty five"
      if (said !== null && said < 10 && toks[b].num === null && before !== undefined && isWord(before) && !PRICE.test(before.key) && !UNIT.test(before.key)) said = null;
      add(a, b, said, toks[a].at, t.end);
      return;
    }
    // the amount AFTER a money or a price word
    let a = i + 1 + (dot || toks[i + 1]?.text === ":" ? 1 : 0);
    if (PRICE.test(t.key) && toks[a] && MONEY.test(toks[a].key)) a += toks[a + 1]?.text === "." ? 2 : 1;
    if (!isNumber(toks[a])) return;
    b = a;
    while (inRun(toks[b + 1]) && !twoDigits(toks[b], toks[b + 1])) b++;
    while (b > a && JOIN.has(toks[b].key)) b--;
    let value = valueOf(toks.slice(a, b + 1), true);
    const after = toks[b + 1];
    // "ధర 2 [a word we do not know]": it may be the rest of the amount
    if (after && isWord(after) && !isNumber(after) && !MONEY.test(after.key) && !CLOSES.has(after.key) && !(a === b && (toks[a].num ?? 0) >= 100)) value = null;
    add(a, b, value, t.at, MONEY.test(after?.key ?? "") ? after.end : toks[b].end);
  });

  // no money word at all: "Saree 1500", "साड़ी ढाई हजार", "Shoes 999 only". From 100 up it is asked as the price; below that it may be a model or a size ("Redmi 13"), so it stays in the name.
  let bare = false;
  if (found.size === 0 && !toks.some((t) => MONEY.test(t.key) || PRICE.test(t.key))) {
    const counted = countIn(text, { from: null, to: null });
    for (let i = 1; i < toks.length && !bare; i++) {
      const prev = toks[i - 1];
      if (!isNumber(toks[i]) || isNumber(prev) || toks[i].at === counted?.num) continue;
      if (MODEL.has(prev.key) || SIZE.has(prev.key) || RANGE.has(prev.key) || STOCK.has(prev.key) || /^(?:moq|order)$/.test(prev.key) || !toks.slice(0, i).some((t) => isWord(t) && !isNumber(t) && !VAGUE.has(t.key))) continue;
      let j = i;
      while (inRun(toks[j + 1]) && !twoDigits(toks[j], toks[j + 1])) j++;
      while (j > i && JOIN.has(toks[j].key)) j--;
      const next = toks[j + 1];
      if (next && !/^[,;.|।!-]$/.test(next.text) && !CLOSES.has(next.key) && !DESCRIBE.has(next.key) && next.at !== counted?.num) continue;
      const value = valueOf(toks.slice(i, j + 1), false);
      if (value === null || value < 100 || value > 1_000_000) continue;
      add(i, j, value, toks[i].at, toks[j].end);
      bare = true;
    }
  }

  const all = [...found.values()].sort((x, y) => x.from - y.from);
  const inside = (i: number) => all.some((f) => i >= f.a && i <= f.b);
  const span = { from: all[0]?.from ?? null, to: all[all.length - 1]?.to ?? null };
  const stock = countIn(text, all.length === 0 ? { from: null, to: null } : all.length === 1 ? all[0] : span);
  const comma = (t: Tok) => /^[,;|।]$/.test(t.text);
  const and = (t: Tok | undefined) => t !== undefined && (JOIN.has(t.key) || t.key === key("మరియు"));
  /** One amount has a money word; behind it stands another word with a bare number ("Shirt 500 rupees, model 25"): not a second amount of this product. */
  const beside = (i: number) => {
    const w = toks[i - 1];
    if (all.length !== 1 || i <= all[0].b || !w || !isWord(w) || toks[i].num === null) return false;
    if (MODEL.has(w.key)) return true;
    if (bare && (toks[i].num ?? 0) >= 100) return false; // "Cement 420, paint 850": two prices
    return toks.slice(all[0].b + 1, i).some(comma) && !isNumber(w) && !VAGUE.has(w.key) && !SAME_ITEM.has(w.key) && !MONEY.test(w.key) && !PRICE.test(w.key) && !and(w);
  };
  // RULE 2: what is a number, or looks like one, and is not explained
  const loose = toks.map((t, i) => {
    if (inside(i) || t.at === stock?.num || beside(i)) return false;
    const digits = /^\d/.test(t.text);
    if (digits && t.code) return false;
    if (!digits && !isKnown(t.key) && !LIKE.test(t.key)) return false;
    let j = i + 1;
    while (isNumber(toks[j]) && !inside(j)) j++; // "రెండున్నర కేజీ"
    if (toks[j] && UNIT.test(toks[j].key) && !inside(j)) return false;
    return !(toks[i - 1] && SIZE.has(toks[i - 1].key));
  });
  const sunday = /^(?:on|sundays?|ఆదివారం|रविवार|ಭಾನುವಾರ)$/;
  const corrected = toks.some((t, i) => CORRECTION.has(t.key) && !sunday.test(toks[i + 1]?.key ?? "") && ![toks[i - 1], toks[i + 1], toks[i + 2]].some((x) => x && STOCK.has(x.key)));
  const near = (i: number) => toks[i] !== undefined && (VAGUE.has(toks[i].key) || MONEY_FROM.test(toks[i].key));
  const vague = all.some((f) => {
    const past = toks.findIndex((t) => t.at >= f.to);
    const start = toks.findIndex((t) => t.at >= f.from);
    return near(start - 1) || near(start - 2) || (past >= 0 && (near(past) || near(past + 1))) || toks.some((t) => t.at >= f.from && t.end <= f.to && (MONEY_FROM.test(t.key) || VAGUE.has(t.key)));
  });

  // other money, a price for a time or for so many: "advance 500 rupees", "100 rupees for 5 pieces", "నెలకి 500 రూపాయలు"
  const other = notSale(toks) || toks.some((t, i) => {
    const prev = toks[i - 1];
    if (workMoney(toks, i)) return true;
    if (OTHER_MONEY.test(t.key)) return !/^(?:in|book)$/.test(prev?.key ?? ""); // ("book in advance" is no money)
    if (PERIODIC.test(t.key) || (PERIOD.test(t.key) && prev !== undefined && EVERY.has(prev.key)) || (PERIOD.test(t.key) && toks[i + 1] && OF.has(toks[i + 1].key) && !isNumber(prev))) return true;
    if (!UNIT.test(t.key) || !isNumber(prev) || prev.num === 1) return false;
    return DATIVE.test(t.key) || (toks[i - 2] !== undefined && /^(?:for|per|every|each|ప్రతి|हर|प्रति|ಪ್ರತಿ)$/.test(toks[i - 2].key));
  });

  // a second name beside the one with the price
  const named = (t: Tok) => isWord(t) && t.key.length > 1 && !MONEY.test(t.key) && !PRICE.test(t.key) && !UNIT.test(t.key) && !VAGUE.has(t.key) && !COUNTED.test(t.key) && !isNumber(t) && !and(t) && !SIZE.has(t.key) && !CLOSES.has(t.key) && !DESCRIBE.has(t.key) && !MODEL.has(t.key) && !CORRECTION.has(t.key) && !LIKE.test(t.key);
  let another = false;
  if (all.length === 1 && !corrected) {
    const start = toks.findIndex((t) => t.at >= all[0].from);
    let cut = start - 1;
    while (cut >= 0 && !comma(toks[cut]) && !and(toks[cut])) cut--;
    if (cut > 0 && toks.slice(cut + 1, start).some(named)) {
      const left = toks.slice(0, cut);
      // "Salt and pepper 50 rupees" is one thing; "Rice 60 kg and dal 120 rupees" is two
      another = left.some(named) && (comma(toks[cut]) || left.some((t) => isNumber(t)));
    }
    const past = toks.findIndex((t) => t.at >= all[0].to);
    if (past >= 0 && and(toks[past]) && toks[past + 1] && named(toks[past + 1])) another = true;
  }

  // two products: another amount (or a bare number) in another part of the sentence, with a name of its own
  const amounts = [...all.map((f) => ({ a: f.a, b: f.b, sure: true })), ...toks.flatMap((t, i) => (loose[i] && t.num !== null && t.num >= 20 ? [{ a: i, b: i, sure: false }] : []))].sort((x, y) => x.a - y.a);
  const several =
    !corrected &&
    amounts.some((x, k) => {
      const y = amounts[k + 1];
      if (!y) return false;
      const between = toks.slice(x.b + 1, y.a);
      const cut = between.findIndex((t) => /^[,;.&|।]$/.test(t.text) || JOIN.has(t.key) || t.key === key("మరియు"));
      if (between.some((t) => RANGE.has(t.key) || SAME_ITEM.has(t.key)) || (cut < 0 && !(x.sure && y.sure))) return false;
      return between.slice(cut + 1).some((t) => isWord(t) && !MONEY.test(t.key) && !PRICE.test(t.key) && !UNIT.test(t.key) && !VAGUE.has(t.key) && !COUNTED.test(t.key) && !isNumber(t) && !JOIN.has(t.key));
    });

  if (all.length === 0) {
    // money was named, but its number is not known here: the name still ends where the number words start
    const m = toks.findIndex((t) => MONEY.test(t.key));
    if (m < 0) return { price: "", from: null, to: null, several, another, bare, amounts: all.map(({ from, to }) => ({ from, to })) };
    let start = m;
    while (start > 0 && m - start < 6 && (isNumber(toks[start - 1]) || LIKE.test(toks[start - 1].key))) start--;
    return { price: "", from: toks[start].at, to: toks[m].end, several, another, bare, amounts: all.map(({ from, to }) => ({ from, to })) };
  }
  const one = !corrected && !vague && !other && !loose.some(Boolean) && all.every((x) => x.value !== null && x.value === all[0].value) ? all[0].value : null;
  // the little words that led to the amount are not part of the name: "Paint under 500 rupees"
  let from = all[0].from;
  for (let i = toks.findIndex((t) => t.at >= from) - 1; i > 0 && (VAGUE.has(toks[i].key) || CORRECTION.has(toks[i].key)); i--) from = toks[i].at;
  return { price: one === null ? "" : String(one), from, to: span.to, several, another, bare, amounts: all.map(({ from, to }) => ({ from, to })) };
}
