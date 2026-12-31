/**
 * Marks in a free text of a message to parents (31 Dec 2026): marks have their own screen (nothing of them is kept here), so a typed text that carries marks is REFUSED (a text that seems to name one child is only a warning: see mentionsChildName in info-rules.ts). ONE table of cases lives in marks-cases.json: every refused text must be refused and every allowed text must pass; the API checks the same table. Pure.
 */
const L = "\\p{L}\\p{M}";
const whole = (words: readonly string[]) => new RegExp(`(?<![${L}])(?:${words.join("|")})(?![${L}])`, "iu");

/** Words for marks, as WHOLE words (अंकल, अंकित, अंकुर, मार्केट are other words). */
const MARKS_WORD = whole(["marks", "marksheet", "అంకాలు", "మార్కులు", "మార్కులను", "మార్కుల", "మార్క్స్", "अंक", "अंकों", "मार्क्स", "मार्कस", "ಅಂಕ", "ಅಂಕಗಳು", "ಅಂಕಗಳನ್ನು", "ಮಾರ್ಕ್ಸ್"]);
const MARK_SHEET = /\bmark\s+sheet\b/i;
const MARKS_CARD = /\bmarks\s+card\b/i; // "Marks card distribution day" is an event, not marks
const FAIL_WORD = whole(["ఫెయిల్", "ఫెయిల్ అయ్యాడు", "फेल", "ಫೇಲ್"]);
const NAME_FAILED = /\b(?!(?:The|This|That|These|Those|Students|Pupils|Parents|Class|School|Exam|Test|Please|Some|All|Many|Few)\b)[A-Z][a-z]{2,}\s+(?:has\s+|have\s+|had\s+)?failed\b/;
const SCORED = /\bscor(?:e|ed|es)\s*(?:of\s*|:\s*)?\d/i;
const PERCENT = /\d\s*(?:%|percent(?:age)?\b)(?!\s*attendance)/i;
const GRADE_LETTER = /\b[Gg]rade\s*[A-F][+-]?(?![A-Za-z])/;
const RANK = /\brank\s*#?\d|\b\d+(?:st|nd|rd|th)\s+rank\b/i;
const OUT_OF_TOTAL = /\b\d{1,3}\s+out of\s+(?:100|50|25|20)\b/i;
const NUMBER_NAMBAR = /नंबर\s*\d|\d\s*नंबर/;
const FRACTION = /(?<![\d/])(\d{1,3})\s*\/\s*(\d{1,3})(?![\d/])/g;
/** A word before a fraction that makes it a place, a route or a page, not a mark; a word that makes it a day. */
const PLACE_BEFORE = /(?:\b(?:bus|route|room|gate|bay|platform|flight|seat|no|number|page|pg|block|hall|lane|sector|floor|shelf|row|line|train|plot|door|ward)\.?\s*#?)$/i;
const DAY_BEFORE = /(?:\b(?:on|by|from|till|until|before|after|dated?)\s*)$/i;

/** Which rule a text breaks, or null: for a clear sentence, and for the table test. */
export function marksReason(text: string): string | null {
  if (MARKS_CARD.test(text) && !MARKS_WORD_OUTSIDE_CARD(text)) return null;
  if (MARK_SHEET.test(text) || MARKS_WORD.test(text.replace(MARKS_CARD, " "))) return "marks_word";
  if (SCORED.test(text)) return "scored";
  if (PERCENT.test(text)) return "percent";
  if (GRADE_LETTER.test(text)) return "grade_letter";
  if (RANK.test(text)) return "rank";
  if (OUT_OF_TOTAL.test(text)) return "out_of";
  if (NUMBER_NAMBAR.test(text)) return "nambar";
  if (FAIL_WORD.test(text) || NAME_FAILED.test(text)) return "failed";
  for (const m of text.matchAll(FRACTION)) {
    const a = Number(m[1]);
    const b = Number(m[2]);
    const before = text.slice(0, m.index ?? 0);
    if (a > b || b < 2) continue; // (a mark never beats its total)
    if (PLACE_BEFORE.test(before) || DAY_BEFORE.test(before)) continue;
    return "fraction";
  }
  return null;
}
const MARKS_WORD_OUTSIDE_CARD = (text: string): boolean => MARKS_WORD.test(text.replace(MARKS_CARD, " "));

export const mentionsMarks = (text: string): boolean => marksReason(text) !== null;
