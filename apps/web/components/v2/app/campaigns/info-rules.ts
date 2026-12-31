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

export { mentionsMarks } from "./marks-rules";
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
