/**
 * Marks in a free text of a message to parents (31 Dec 2026): marks have their own screen (nothing of them is kept here), so a typed text that carries marks is REFUSED (a text that seems to name one child is only a warning: see mentionsChildName in info-rules.ts). ONE table of cases lives in marks-cases.json: every refused text must be refused and every allowed text must pass; the API checks the same table. Pure.
 */
const L = "\\p{L}\\p{M}";
const whole = (words: readonly string[]) => new RegExp(`(?<![${L}])(?:${words.join("|")})(?![${L}])`, "iu");

/** Devanagari, Telugu and Kannada digits read as 0-9 (so ३५/१०० is 35/100). */
const DIGITS: Record<string, string> = Object.fromEntries([..."०१२३४५६७८९"].map((c, i) => [c, String(i)]).concat([..."౦౧౨౩౪౫౬౭౮౯"].map((c, i) => [c, String(i)]), [..."೦೧೨೩೪೫೬೭೮೯"].map((c, i) => [c, String(i)])));
const normDigits = (text: string): string => text.replace(/[०-९౦-౯೦-೯]/g, (c) => DIGITS[c] ?? c);

/** Words for marks, as WHOLE words (अंकल, अंकित, अंकुर, मार्केट are other words). */
const MARKS_WORD = whole(["marks", "marksheet", "అంకాలు", "మార్కులు", "మార్కులను", "మార్కుల", "మార్క్స్", "अंक", "अंकों", "मार्क्स", "मार्कस", "ಅಂಕ", "ಅಂಕಗಳು", "ಅಂಕಗಳನ್ನು", "ಮಾರ್ಕ್ಸ್"]);
const MARK_SHEET = /\bmark\s+sheet\b/i;
/** "Marks card distribution day" is an event: ONLY these two words are taken out, every other rule still looks at the rest ("Marks card: Ravi 35/100" is refused). */
const MARKS_CARD = /\bmarks\s+card\b/gi;
const FAIL_WORD = whole(["ఫెయిల్", "ఫెయిల్ అయ్యాడు", "फेल", "ಫೇಲ್"]);
/** A capitalised word before 'failed' is taken for a name unless it is a thing (Lift failed, Power failed). */
const NOT_NAMES = "The|This|That|These|Those|Students|Pupils|Parents|Class|School|Exam|Test|Please|Some|All|Many|Few|Lift|Bus|Van|Power|Network|Internet|Server|Light|Lights|Fan|Fans|Projector|Printer|Machine|System|Site|Website|App|Camera|Gate|Water|Supply|Bell|Payment|Transaction|Delivery|Booking|Call|Message|Email|Login|Update|Delivery|Plan|Attempt|Upload|Download";
const NAME_FAILED = new RegExp(`\\b(?!(?:${NOT_NAMES})\\b)[A-Z][a-z]{2,}\\s+(?:has\\s+|have\\s+|had\\s+)?failed\\b`);
const SCORED = /\bscor(?:e|ed|es)\s*(?:of\s*|:\s*)?\d/i;
/** A number with %, percent, per cent or the same words in Telugu, Hindi and Kannada, unless it is attendance, an offer or a discount. */
const PERCENT = new RegExp(`\\d\\s*(?:%|per\\s*cent(?:age)?\\b|percent(?:age)?\\b|శాతం|प्रतिशत|ಶೇಕಡಾ|ಶೇ\\.?)(?!\\s*(?:attendance|off\\b|discount|cashback|concession|more\\b|less\\b|extra\\b|increase|hike))`, "iu");
const GRADE_LETTER = /\b[Gg][Rr][Aa][Dd][Ee]\s*[A-F][+-]?(?![A-Za-z])/;
const RANK = /\brank\s*[:#-]?\s*\d|\b\d+(?:st|nd|rd|th)\s+rank\b/i;
/** "35 out of 40": a typical total of marks, unless it counts things ("15 out of 40 seats"). */
const OUT_OF_TOTAL = /\b\d{1,3}\s+out of\s+(?:10|20|25|30|40|50|80|100)\b(?!\s*(?:seats?|students?|children|kids|pupils|places|people|tickets?|parents|chairs|buses|rooms|classes|days|questions|spots|slots|families))/i;
const NUMBER_NAMBAR = /(?:नंबर|नम्बर)\s*\d|\d\s*(?:नंबर|नम्बर)/;
/** A place word before 'नंबर 3' (गेट नंबर 3, बस नंबर 5) makes it a place, not marks. */
const NAMBAR_PLACE = /(?:गेट|बस|रूट|कमरा|कक्षा|क्लास|रोल|पेज|मोबाइल|फोन|व्हाट्सएप|ऑफिस|हॉल|गली|टेबल|सीट|प्लॉट|ब्लॉक|वार्ड|फ्लोर)\s*(?:नंबर|नम्बर)\s*\d/;
const FRACTION = /(?<![\d/])(\d{1,3})\s*\/\s*(\d{1,3})(?![\d/])/g;
/** A word before a fraction that makes it a place, a route or a page, not a mark; a word that makes it a day. */
const PLACE_BEFORE = /(?:\b(?:bus|route|room|gate|bay|platform|flight|seat|no|number|page|pg|block|hall|lane|sector|floor|shelf|row|line|train|plot|door|ward)\.?\s*#?)$/i;
/** A day range: "5/10 - 7/10", "5/10 to 7/10": the first of the two has a day after it. */
const RANGE_AFTER = /^\s*(?:to|till|until|and|-|–)\s*\d{1,2}\s*\/\s*\d{1,2}/i;
const DAY_BEFORE = /(?:\b(?:on|by|from|till|until|before|after|dated?|to|and|between|upto|up to)\s*)$|[-–]\s*$/i;

/** Which rule a text breaks, or null: for a clear sentence, and for the table test. */
export function marksReason(raw: string): string | null {
  // only the words 'marks card' are taken out; every other rule looks at the rest
  const text = normDigits(raw).replace(MARKS_CARD, " ");
  if (MARK_SHEET.test(text) || MARKS_WORD.test(text)) return "marks_word";
  if (SCORED.test(text)) return "scored";
  if (PERCENT.test(text)) return "percent";
  if (GRADE_LETTER.test(text)) return "grade_letter";
  if (RANK.test(text)) return "rank";
  if (OUT_OF_TOTAL.test(text)) return "out_of";
  if (NUMBER_NAMBAR.test(text) && !(NAMBAR_PLACE.test(text) && !/\d\s*(?:नंबर|नम्बर)/.test(text))) return "nambar";
  if (FAIL_WORD.test(text) || NAME_FAILED.test(text)) return "failed";
  for (const m of text.matchAll(FRACTION)) {
    const a = Number(m[1]);
    const b = Number(m[2]);
    const before = text.slice(0, m.index ?? 0);
    if (a > b || b < 2) continue; // (a mark never beats its total)
    if (PLACE_BEFORE.test(before) || DAY_BEFORE.test(before) || RANGE_AFTER.test(text.slice((m.index ?? 0) + m[0].length))) continue;
    return "fraction";
  }
  return null;
}

export const mentionsMarks = (text: string): boolean => marksReason(text) !== null;
