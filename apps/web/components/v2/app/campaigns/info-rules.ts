/**
 * The rules of a school's "information" message (contract docs/contracts/school-messages.md, 30 Dec 2026): the school's own words, no AI, at most 300 characters and at most ONE link, `https://` only, never a link shortener. The API and the
 * database check the same; this is for the person typing (a clear line at the field, and the warning on the preview). Pure: no request.
 */
export const INFO_MAX = 300;
const SHORTENERS = ["bit.ly", "tinyurl.com", "goo.gl", "t.co", "is.gd", "cutt.ly", "rb.gy", "shorturl.at", "ow.ly", "buff.ly", "tiny.cc", "rebrand.ly", "lnkd.in"];

export type LinkProblem = "not_https" | "shortener" | "bad";
/** The link field: empty is fine (no link); anything else must be one plain https address that is not a shortener. */
export function readLink(raw: string): { ok: true; link: string | null } | { ok: false; problem: LinkProblem } {
  const text = raw.trim();
  if (text === "") return { ok: true, link: null };
  if (/^http:\/\//i.test(text)) return { ok: false, problem: "not_https" };
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    return { ok: false, problem: "bad" };
  }
  if (url.protocol !== "https:" || /\s/.test(text) || url.username !== "" || url.password !== "") return { ok: false, problem: url.protocol === "https:" ? "bad" : "not_https" };
  const host = url.hostname.toLowerCase().replace(/^www\./, "");
  if (SHORTENERS.some((s) => host === s || host.endsWith(`.${s}`))) return { ok: false, problem: "shortener" };
  return { ok: true, link: url.toString() };
}

/** A link typed inside the text itself would be a second link: the message carries one, in its own field. */
export const linkInText = (text: string): boolean => /https?:\/\/|www\./i.test(text);

/**
 * Marks belong on the Marks screen, never in a free text (a REFUSAL, checked on the server too). What counts: the word "marks" or "mark sheet", "scored 35", a mark over a total ("35/100", "35 out of 100": the totals 20, 25, 50 and 100 only, so a date such as 5/10 is never read as one), a rank ("rank 3", "3rd rank"), and the same words in Telugu, Hindi and Kannada. What does NOT count: "Grade 5 annual day", "100% attendance day", "out of the bag", "mark the date".
 */
const MARKS_WORDS = ["మార్కులు", "మార్క్స్", "మార్కు", "మార్క్", "अंक", "मार्क्स", "मार्क", "ಅಂಕಗಳು", "ಅಂಕ", "ಮಾರ್ಕ್ಸ್", "ಮಾರ್ಕ್"];
export const mentionsMarks = (text: string): boolean =>
  /\b(marks|marksheet|mark sheet|report card)\b/i.test(text) ||
  /\bscor(?:e|ed|es)\s*(?:of\s*|:\s*)?\d/i.test(text) ||
  /\b\d{1,3}\s*\/\s*(?:100|50|25|20)\b(?!\s*\/)/.test(text) ||
  /\b\d{1,3}\s+out of\s+\d{1,3}\b/i.test(text) ||
  /\brank\s*#?\d|\b\d+(?:st|nd|rd|th)\s+rank\b/i.test(text) ||
  MARKS_WORDS.some((w) => text.includes(w));
/** A `{{` or `}}` (or any single brace) in a typed text would be taken for one of our own blanks ({{name}}, {{business}}): never allowed. */
export const hasBraces = (text: string): boolean => /[{}]/.test(text);

/**
 * A text that seems to name one child: a WARNING ("Is this about one child? This goes to every parent"), never a refusal. `names` = the first names of the students of the class it goes to; a name under three letters is ignored so that "Ai" does not flag every sentence. Latin names match whole words, other scripts match inside the text.
 */
export function mentionsChildName(text: string, names: readonly string[]): boolean {
  const lower = text.toLowerCase();
  return names.some((raw) => {
    const n = raw.trim().toLowerCase();
    if (n.length < 3) return false;
    return /^[a-z' .-]+$/.test(n) ? new RegExp(`(^|[^a-z])${n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}([^a-z]|$)`).test(lower) : lower.includes(n);
  });
}
