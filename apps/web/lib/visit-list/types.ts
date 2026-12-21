/**
 * The visit list (owner's line RC-VISIT1, 21 Dec 2026; the contract with C1: docs/contracts/visit-lists.md): people who visited or spoke to the shop and agreed to a call. Each may be called within 7 days of the visit, only about what
 * they asked. Browser-safe: the shapes, the reading of a pasted list and the checks a row must pass before anything is sent. The API checks everything again and has the last word.
 */
export type VisitSettings = { /** The sentence the person confirms: the API's own words, stored as the proof. Never a text of the web. */ statement: string; statementLanguage: string; statementVersion: string; maxPeople: number; days: number };
export type VisitPerson = { name: string; phone: string; /** YYYY-MM-DD, a day in India */ visitedOn: string; askedAbout: string };
export const LEFT_OUT = ["bad_phone", "visit_too_old", "visit_in_future", "asked_about_missing", "asked_about_not_allowed", "do_not_call", "duplicate"] as const;
export type LeftOut = { row: number; reason: string };
export type VisitAdded = { listId: string; added: number; leftOut: LeftOut[]; /** the latest last day of the list */ callUntil: string | null };
export type VisitError = "consent" | "changed" | "forbidden" | "read_only" | "invalid" | "not_available" | "down";

export const NAME_MAX = 80;
export const ASKED_MIN = 2;
export const ASKED_MAX = 120;
const DAY_MS = 86_400_000;
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

const iso = (y: number, m: number, d: number): string | null => {
  const at = new Date(Date.UTC(y, m - 1, d));
  return at.getUTCFullYear() === y && at.getUTCMonth() === m - 1 && at.getUTCDate() === d ? at.toISOString().slice(0, 10) : null;
};
/** How many days before `today` a day is (negative = after it). */
export const daysAgo = (day: string, today: string): number => Math.round((Date.parse(`${today}T00:00:00Z`) - Date.parse(`${day}T00:00:00Z`)) / DAY_MS);

/** A date as people in India write it, day first: "21/12/2026", "21-12-26", "21.12", "21 Dec", "21 Dec 2026", or 2026-12-21. Without a year it is the nearest such day to `today`. Anything else is null: never a guess. */
export function readDate(text: string, today: string): string | null {
  const s = text.trim().toLowerCase();
  const full = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (full) return iso(+full[1], +full[2], +full[3]);
  const num = /^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}|\d{2}))?$/.exec(s);
  const word = /^(\d{1,2})\s*(?:st|nd|rd|th)?[\s-]+([a-z]{3,9})\.?(?:[\s,-]+(\d{4}|\d{2}))?$/.exec(s);
  const found = num ?? word;
  if (!found) return null;
  const month = num ? +num[2] : MONTHS.indexOf(found[2].slice(0, 3)) + 1;
  if (month < 1) return null;
  if (found[3]) return iso(found[3].length === 2 ? 2000 + +found[3] : +found[3], month, +found[1]);
  const year = +today.slice(0, 4);
  const near = [year - 1, year, year + 1].map((y) => iso(y, month, +found[1])).filter((d): d is string => d !== null);
  return near.sort((a, b) => Math.abs(daysAgo(a, today)) - Math.abs(daysAgo(b, today)))[0] ?? null;
}

const digitsOf = (s: string): string => s.replace(/\D/g, "");
/** Ten digits, with or without 0 or 91 in front. The API decides what it can call. */
export const looksLikePhone = (s: string): boolean => /^[+0-9][0-9 ()-]*$/.test(s.trim()) && /^(?:91|0)?[6-9]\d{9}$/.test(digitsOf(s));

/** One person per line, the four parts split by commas, tabs or semicolons, in any order for name, phone and date; what is left over is what they asked. A part that is not there stays empty, for the person to fill in. */
export function readPasted(text: string, today: string, max: number): { people: VisitPerson[]; tooMany: boolean } {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter((l) => l !== "");
  const people = lines.slice(0, max + 1).map((line): VisitPerson => {
    const parts = line.split(/\s*[,;\t|]\s*/).map((p) => p.replace(/^"|"$/g, "").trim()).filter((p) => p !== "");
    const phoneAt = parts.findIndex(looksLikePhone);
    const dateAt = parts.findIndex((p, i) => i !== phoneAt && readDate(p, today) !== null);
    const rest = parts.filter((_, i) => i !== phoneAt && i !== dateAt);
    return { name: (rest[0] ?? "").slice(0, NAME_MAX), phone: phoneAt >= 0 ? parts[phoneAt] : "", visitedOn: dateAt >= 0 ? (readDate(parts[dateAt], today) as string) : "", askedAbout: rest.slice(1).join(", ").slice(0, ASKED_MAX) };
  });
  // a heading line ("Name, Phone, Date, Asked about") has no phone and no date
  const body = people.length > 1 && people[0].phone === "" && people[0].visitedOn === "" ? people.slice(1) : people;
  return { people: body.slice(0, max), tooMany: lines.length - (people.length - body.length) > max };
}

/** What is missing or wrong in one row before it is sent, as closed words (`vl.p.*`); empty = it can go. */
export type RowProblem = "name" | "phone" | "date" | "old" | "future" | "asked";
export function problemsOf(p: VisitPerson, today: string, days: number): RowProblem[] {
  const out: RowProblem[] = [];
  const day = readDate(p.visitedOn, today);
  if (p.name.trim() === "") out.push("name");
  if (!looksLikePhone(p.phone)) out.push("phone");
  if (day === null) out.push("date");
  else if (daysAgo(day, today) < 0) out.push("future");
  else if (daysAgo(day, today) > days) out.push("old");
  if (p.askedAbout.trim().length < ASKED_MIN) out.push("asked");
  return out;
}
/** A row nobody has touched is not a person. */
export const isEmptyRow = (p: VisitPerson): boolean => p.name.trim() === "" && p.phone.trim() === "" && p.visitedOn.trim() === "" && p.askedAbout.trim() === "";
