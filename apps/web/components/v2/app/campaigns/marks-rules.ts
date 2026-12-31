/**
 * Marks in a free text of a message to parents (31 Dec 2026): marks have their own screen (nothing of them is kept here), so a typed text that carries marks is REFUSED (a text that seems to name one child is only a warning: see mentionsChildName in info-rules.ts). ONE table of cases lives in marks-cases.json: every refused text must be refused and every allowed text must pass; the API checks the same table. Pure.
 */
const L = "\\p{L}\\p{M}";
const whole = (words: readonly string[]) => new RegExp(`(?<![${L}])(?:${words.join("|")})(?![${L}])`, "iu");

/** Devanagari, Telugu and Kannada digits read as 0-9 (so ३५/१०० is 35/100). */
const DIGITS: Record<string, string> = Object.fromEntries([..."०१२३४५६७८९"].map((c, i) => [c, String(i)]).concat([..."౦౧౨౩౪౫౬౭౮౯"].map((c, i) => [c, String(i)]), [..."೦೧೨೩೪೫೬೭೮೯"].map((c, i) => [c, String(i)])));
const normDigits = (text: string): string => text.replace(/[०-९౦-౯೦-೯]/g, (c) => DIGITS[c] ?? c);

/** Words for marks, as WHOLE words (अंकल, अंकित, अंकुर, मार्केट are other words). */
const MARKS_WORD = whole(["marks", "marksheet", "అంకాలు", "మార్కులు", "మార్కులను", "మార్కుల", "మార్కులతో", "మార్కులకు", "మార్క్స్", "अंक", "अंकों", "मार्क्स", "मार्कस", "ಅಂಕ", "ಅಂಕಗಳು", "ಅಂಕಗಳನ್ನು", "ಅಂಕಗಳಿಂದ", "ಅಂಕಗಳಿಗೆ", "ಮಾರ್ಕ್ಸ್"]);
const MARK_SHEET = /\bmark\s+sheet\b/i;
/** Event phrases that carry a marks word but are not marks: ONLY these words are taken out ("Marks card: Ravi 35/100" is still refused). */
const EVENT_PHRASES = /\bmarks\s+card\b|\bmark\s*sheets?\s+(?:collection|distribution|day)\b/gi;
const FAIL_WORD = whole(["ఫెయిల్", "ఫెయిల్ అయ్యాడు", "फेल", "अनुत्तीर्ण", "ಫೇಲ್"]);
/** A capitalised word before 'failed' is taken for a name unless it is a thing (Lift failed, Power failed). */
const NOT_NAMES = "The|This|That|These|Those|Students|Pupils|Parents|Class|School|Exam|Test|Please|Some|All|Many|Few|Lift|Bus|Van|Power|Network|Internet|Server|Light|Lights|Fan|Fans|Projector|Printer|Machine|System|Site|Website|App|Camera|Gate|Water|Supply|Bell|Payment|Transaction|Delivery|Booking|Call|Message|Email|Login|Update|Plan|Attempt|Upload|Download";
const NAME_FAILED = new RegExp(`\\b(?!(?:${NOT_NAMES})\\b)[A-Z][a-z]{2,}\\s+(?:has\\s+|have\\s+|had\\s+)?failed\\b`);
/** 'failed' followed by a subject is marks whoever failed it (even a lower-case name). */
const FAILED_SUBJECT = /\bfail(?:ed|s)?\s+(?:in\s+|the\s+)?(?:maths?|science|english|hindi|telugu|kannada|social|exams?|tests?|subjects?|class)\b/i;
const SCORED = /\bscor(?:e|ed|es)\s*(?:of\s*|:\s*)?\d/i;
/** A number with %, percent, per cent or the same words in Telugu, Hindi and Kannada, unless it is attendance, an offer, a discount or a fee ("20% fee discount", "10% late fee", "10% GST"). */
const PERCENT = new RegExp(`\\d\\s*(?:%|per\\s*cent(?:age)?\\b|percent(?:age)?\\b|శాతం|प्रतिशत|ಶೇಕಡಾ|ಶೇ\\.?)(?!\\s*(?:attendance|off\\b|discount|cashback|concession|fees?\\b|late\\b|gst|tax|interest|scholarship|rebate|waiver|reduction|hike\\s+in\\s+fees?))`, "iu");
const GRADE_LETTER = /\b[Gg][Rr][Aa][Dd][Ee]\s*[:\-]?\s*[A-F][+-]?(?![A-Za-z])/;
const RANK = /\brank\s*[:#-]?\s*\d|\b\d+(?:st|nd|rd|th)\s+rank\b|\b(?:first|second|third|fourth|fifth|top)\s+rank\b/i;
/** "35 out of 40", "35 of 50": a typical total of marks, unless it counts things ("15 out of 40 seats"). Questions count as marks ("28 out of 30 questions"). */
const OUT_OF_TOTAL = /\b\d{1,3}\s+(?:out\s+of|of)\s+(?:10|20|25|30|40|50|80|100)\b(?!\s*(?:seats?|students?|children|kids|pupils|places|people|tickets?|parents|chairs|buses|rooms|classes|days|spots|slots|families))/i;
/** "Ravi: 82": a name, a colon and a number (a label such as Time: 10 is not a name). */
const NAME_COLON_NUMBER = /\b(?!(?:Time|Date|Day|Room|Hall|Bus|Gate|Class|Page|Phone|Fee|Fees|Amount|Rs|Total|Seat|Seats|Venue|Floor|Block|Grade|Mobile|Call|Contact|Last|First|Step|Item|No)\b)[A-Z][a-z]{2,}\s*:\s*\d{1,3}\b/;
const NUMBER_NAMBAR = /(?:नंबर|नम्बर)\s*\d|\d\s*(?:नंबर|नम्बर)/;
/** A place phrase is REMOVED from the text before the rules look at it ("गेट नंबर 3", "Bus 12/25", "Class 5/6"): the rest of the text is still checked. */
const NAMBAR_PLACE = /(?:गेट|बस|रूट|कमरा|कक्षा|क्लास|रोल|पेज|मोबाइल|फोन|व्हाट्सएप|ऑफिस|हॉल|गली|टेबल|सीट|प्लॉट|ब्लॉक|वार्ड|फ्लोर)\s*(?:नंबर|नम्बर)\s*\d+/g;
const PLACE_FRACTION = /\b(?:bus|route|room|gate|bay|platform|flight|seat|no|number|page|pg|block|hall|lane|sector|floor|shelf|row|line|train|plot|door|ward|class|section)\.?\s*#?\d{1,3}\s*\/\s*\d{1,3}\b/gi;
const FRACTION = /(?<![\d/])(\d{1,3})\s*\/\s*(\d{1,3})(?![\d/])/g;
/** A fraction can be a day (day 1-31, month 1-12) ONLY when a word before says it is about a day ("on 5/10", "Meeting 5/10", "Half day 1/2"), or it is one end of a range of two days ("5/10 to 7/10"). A bare "7/10" or "Ravi 9/10" is a mark; "35/100" is never a day. */
const isDay = (a: number, b: number) => a >= 1 && a <= 31 && b >= 1 && b <= 12;
const DAY_WORD_BEFORE = /\b(?:on|by|from|till|until|before|after|dated?|meeting|holidays?|closed|exams?|tests?|day|days|trip|event|starts?|ends?|between|due|visit|open|opens|function)\s*:?\s*$/i;
const RANGE_AFTER = /^\s*(?:to|till|until|and|-|–)\s*(\d{1,2})\s*\/\s*(\d{1,2})(?![\d/])/i;
const RANGE_BEFORE = /(?<![\d/])(\d{1,2})\s*\/\s*(\d{1,2})\s*(?:to|till|until|and|-|–)\s*$/i;
const rangeDay = (m: RegExpMatchArray | null): boolean => m !== null && isDay(Number(m[1]), Number(m[2]));

/** Which rule a text breaks, or null: for a clear sentence, and for the table test. */
export function marksReason(raw: string): string | null {
  // event phrases and place phrases are taken out; every other rule looks at the rest
  const text = normDigits(raw).replace(EVENT_PHRASES, " ").replace(NAMBAR_PLACE, " ").replace(PLACE_FRACTION, " ");
  if (MARK_SHEET.test(text) || MARKS_WORD.test(text)) return "marks_word";
  if (SCORED.test(text)) return "scored";
  if (PERCENT.test(text)) return "percent";
  if (GRADE_LETTER.test(text)) return "grade_letter";
  if (RANK.test(text)) return "rank";
  if (OUT_OF_TOTAL.test(text)) return "out_of";
  if (NAME_COLON_NUMBER.test(text)) return "name_number";
  if (NUMBER_NAMBAR.test(text)) return "nambar";
  if (FAIL_WORD.test(text) || NAME_FAILED.test(text) || FAILED_SUBJECT.test(text)) return "failed";
  for (const m of text.matchAll(FRACTION)) {
    const a = Number(m[1]);
    const b = Number(m[2]);
    if (a > b || b < 2) continue; // (a mark never beats its total)
    if (isDay(a, b)) {
      const before = text.slice(0, m.index ?? 0);
      const after = text.slice((m.index ?? 0) + m[0].length);
      if (DAY_WORD_BEFORE.test(before) || rangeDay(after.match(RANGE_AFTER)) || rangeDay(before.match(RANGE_BEFORE))) continue;
    }
    return "fraction";
  }
  return null;
}

export const mentionsMarks = (text: string): boolean => marksReason(text) !== null;
