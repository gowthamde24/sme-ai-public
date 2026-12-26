import type { Lang } from "@/i18n/lang";
import { clockWord } from "@/lib/jobs/clock-words";
import type { Knows, KnowsKey, Week, Weekday } from "@/lib/api/assistant-knows";
import type { PriceRange, SetupAnswer, SetupDraft, SetupField, SetupValue, Refusal } from "@/lib/api/setup-draft";
import { FILE_ACCEPT, FILE_MAX_BYTES } from "@/lib/context/types";
import { rupeesToPaise } from "@/lib/money";

/** The rules of "talk once, confirm" with no screen in them. Client-safe: only types come from the API files. */

/** The words OneGoStart needs: `wordsFor(lang, ONEGO_WORDS)`. (`knows.` and the day names are drawn by its last screen too.) */
export const ONEGO_WORDS = ["og.", "knows.", "sv6.hours."] as const;

/** The files are those of the notes upload ("About my business"), and so is the largest size: one number for both (lib/context/types.ts, the API's 3 MB). */
export const SETUP_FILE_ACCEPT = FILE_ACCEPT;
export const MAX_SETUP_FILE_BYTES = FILE_MAX_BYTES;
export const MAX_SETUP_TEXT = 20_000;
export const endingOf = (name: string): string => /\.([a-z0-9]+)$/i.exec(name)?.[1].toLowerCase() ?? "";
export const fileAllowed = (ending: string): boolean => /^[a-z]+$/.test(ending) && FILE_ACCEPT.split(",").includes(`.${ending}`);

export type DraftOutcome = { ok: true; draft: SetupDraft } | { ok: false; code: Refusal };
/** `knows`: read again after the save; null = could not be read (the answer is saved all the same). */
/** `skipped` (C1 #1710): entries of a list left out because another of the shop's lists already has that name (a price there was not changed); absent = none. */
export type ConfirmOutcome = { ok: true; knows: Knows | null; skipped?: number } | { ok: false; code: Refusal };
export type OneGoActions = {
  /** Text only: a file goes to the route `<workspace>/setup-draft` (send-file.ts), because a server action takes at most 1 MB. */
  draft: (input: { text: string; language: Lang }) => Promise<DraftOutcome>;
  confirm: (input: { draftId: string; field: SetupField; value: SetupValue }) => Promise<ConfirmOutcome>;
  knows: () => Promise<Knows | null>;
};

export const ORDER: readonly SetupField[] = ["name", "town", "address_line", "hours", "items", "price_ranges", "prices", "never_promise", "call_back_person"];
export const DAYS: readonly Weekday[] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
/** The API's own limits. An item name is at most ITEM_MAX letters, a thing never to promise PHRASE_MAX. */
export const LINE_MAX: Partial<Record<SetupField, number>> = { name: 120, town: 80, address_line: 160, call_back_person: 40 };
export const ITEM_MAX = 120;
const PHRASE_MAX = 80;
const LIST_MAX = 50;
const NEVER_MAX = 20;
const PAISE_MAX = 10_000_000_000;

/** `answer` null = the owner has not told it yet. */
export type Question = { field: SetupField; answer: SetupAnswer | null };
export type Told = { [F in SetupField]: { field: F; value: Extract<SetupAnswer, { field: F }>["value"] } }[SetupField];
/** A sentence of the dictionary with what goes into it; `day` is a weekday whose name the screen puts in. */
export type Note = { key: string; n?: number; day?: Weekday };
/**
 * One row of the review page. `told`: what will be sent, null = nothing (it is then in "Not told yet"). `typed`: the edit box as the person last used it, null = never. `open`: the edit box while it is open, with how it looked when it opened.
 * `sent`: the parts the API has saved already (one row of mixed prices is two confirms).
 */
export type Row = { question: Question; told: Told | null; typed: Form | null; open: { form: Form; start: string } | null; over: "adds" | "changes" | null; state: "idle" | "saving" | "saved" | "failed"; note: Note | null; sent: readonly SetupField[]; /** the person took the drafted answer out */ out: boolean };
/** What a confirm saved, and what the draft had said then: a second draft that says either of the two again brings nothing new. */
export type Saved = { field: SetupField; value: SetupValue; drafted: SetupValue | null };

const KNOWN_AS: Record<SetupField, KnowsKey> = { name: "name_town", town: "name_town", address_line: "address_map", hours: "hours", items: "sells", price_ranges: "prices", prices: "prices", never_promise: "never_promise", call_back_person: "call_back" };
const plain = (s: string): string => s.trim().replace(/\s+/g, " ").toLowerCase();
const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b);

/** The name and the town as the setup page read them from the business profile; "" = not there. */
export type ProfileNow = { name: string; town: string };

/**
 * What the assistant already has for this field. `value` only where the API tells it (the name, the town, the hours, the person); the address, the lists and the prices are only known to be there.
 * The name and the town also come from the profile the page read (`profile`): the API's "name and town" is known only when BOTH are there, so a shop with only the town missing would otherwise be asked its name again.
 */
function knownOf(field: SetupField, knows: Knows | null, profile: ProfileNow | null = null): { known: boolean; value: string | Week | null } {
  const item = knows?.available ? knows.items.find((i) => i.key === KNOWN_AS[field]) : undefined;
  // a name with no town (C1 #1709: data {name, town: null} while "name and town" is not known yet) still says the name
  const fact = item?.known || item?.fact?.kind === "name" ? item.fact : null;
  // the assistant's own answer first (read at this very draft); the page's read only where that says nothing
  if (fact?.kind === "name" && (field === "name" || fact.town !== null)) return { known: true, value: field === "town" ? fact.town : fact.name };
  const own = field === "name" ? profile?.name.trim() : field === "town" ? profile?.town.trim() : undefined;
  if (own) return { known: true, value: own };
  if (!item?.known || fact?.kind === "name") return { known: false, value: null }; // (a "name and town" fact here has no town)
  if (fact?.kind === "person") {
    // who calls back: the business type's default (`saved: false`) was never told, so nothing is "saved now"; only a typed name is a value to compare (never "owner" or "team" as a guessed name)
    if (fact.saved === false) return { known: false, value: null };
    const word = /^(owner|team)$/i.test(fact.name.trim()); // the raw word of a shop that never chose (#1709) is never a name
    return { known: true, value: fact.who === "name" || (fact.who === undefined && !word) ? fact.name : null };
  }
  return { known: true, value: fact?.kind === "hours" ? fact.week : null };
}

const sameHours = (a: Week, b: Week): boolean => DAYS.every((d) => a[d]?.open === b[d]?.open && a[d]?.close === b[d]?.close);
function saysTheSame({ value }: SetupAnswer, known: string | Week | null): boolean {
  if (typeof value === "string") return typeof known === "string" && plain(value) === plain(known);
  return known !== null && typeof known === "object" && !Array.isArray(value) && sameHours(value, known);
}

/**
 * The rows of the review page in the fixed order. A field without a usable answer is "not told yet" whether or not the API listed it, so an answer that was dropped as odd is not lost in silence; what the assistant already knows is left out,
 * unless the owner said something else now (`over`: saving adds to it, or changes it). Prices are one row when neither or one kind was told, two when both were. `kept`: rows the person changed before an earlier draft ran out; they take the
 * place of the new ones.
 */
export function rowsOf(draft: SetupDraft, knows: Knows | null, saved: readonly Saved[] = [], kept: readonly Row[] = [], profile: ProfileNow | null = null): Row[] {
  const answerOf = (f: SetupField) => draft.answers.find((a) => a.field === f) ?? null;
  const done = (f: SetupField) => saved.some((s) => s.field === f);
  const mine = (f: SetupField) => kept.find((r) => r.question.field === f || r.told?.field === f);
  const rows = ORDER.flatMap((field): Row[] => {
    if (mine(field)) return [];
    const answer = answerOf(field);
    const { known, value } = knownOf(field, knows, profile);
    if (!answer) {
      const priced = field === "price_ranges" && (answerOf("prices") !== null || done("prices") || mine("prices") !== undefined);
      // who calls back is optional (only for a customer who asks for a person; 23 Dec 2026): never listed as "Not told yet"
      if (field === "prices" || field === "call_back_person" || priced || known || done(field)) return [];
    } else if (saysTheSame(answer, value) || saved.some((s) => s.field === field && (same(s.value, answer.value) || same(s.drafted, answer.value)))) return [];
    const over = !answer || !(known || done(field)) ? null : field === "items" || field === "never_promise" ? "adds" : "changes";
    return [{ question: { field, answer }, told: answer ? ({ field, value: answer.value } as Told) : null, typed: null, open: null, over, state: "idle", note: null, sent: [], out: false }];
  });
  return [...rows, ...kept.map((r): Row => ({ ...r, open: null, state: "idle", note: null, sent: [] }))].sort((a, b) => ORDER.indexOf(a.question.field) - ORDER.indexOf(b.question.field));
}

const oneAmount = (r: PriceRange): boolean => r.from_paise === r.up_to_paise;
/** What is confirmed for a row: one field, but a price list where some things have ONE amount goes as `prices` for those and `price_ranges` for the rest, so nobody is ever told "from 500 up to 500" (the API puts both into the same list). */
export function sendsOf(told: Told): Told[] {
  if (told.field !== "price_ranges" || !told.value.some(oneAmount)) return [told];
  const ranges = told.value.filter((r) => !oneAmount(r));
  const singles: Told = { field: "prices", value: told.value.filter(oneAmount).map((r) => ({ name: r.name, paise: r.from_paise })) };
  return ranges.length > 0 ? [singles, { field: "price_ranges", value: ranges }] : [singles];
}
/** The name of the row's field: "Prices, from and up to" only when there is such a price. */
export const labelOf = ({ question, told }: Row): string => `og.f.${question.field === "price_ranges" && !(told?.field === "price_ranges" && told.value.some((r) => !oneAmount(r))) ? "prices" : question.field}`;
/** Typing that has not been taken over yet. An edit box that was only opened is not in the way. */
export const unfinished = ({ open }: Row): boolean => open !== null && JSON.stringify(open.form) !== open.start;

export type DayForm = { closed: boolean; open: string; close: string };
export type AmountRow = { id: number; name: string; from: string; upTo: string };
/** What the edit box holds while it is being typed. */
export type Form = { kind: "line"; text: string } | { kind: "lines"; text: string } | { kind: "hours"; days: Record<Weekday, DayForm> } | { kind: "amounts"; range: boolean; rows: AmountRow[] };

const rupees = (paise: number): string => (paise % 100 === 0 ? String(paise / 100) : `${Math.floor(paise / 100)}.${String(paise % 100).padStart(2, "0")}`);
export const emptyRow = (rows: readonly AmountRow[]): AmountRow => ({ id: Math.max(0, ...rows.map((r) => r.id)) + 1, name: "", from: "", upTo: "" });

/** The edit box as it opens: the drafted value, or empty (nothing is guessed). */
export function formOf({ field, answer }: Question): Form {
  switch (field) {
    case "hours":
      return { kind: "hours", days: Object.fromEntries(DAYS.map((d) => { const h = answer?.field === "hours" ? answer.value[d] : undefined; return [d, { closed: h === null, open: h?.open ?? "", close: h?.close ?? "" }]; })) as Record<Weekday, DayForm> };
    case "items":
      return { kind: "lines", text: answer?.field === "items" ? answer.value.map((i) => i.name).join("\n") : "" };
    case "never_promise":
      return { kind: "lines", text: answer?.field === "never_promise" ? answer.value.join("\n") : "" };
    case "price_ranges":
      return { kind: "amounts", range: true, rows: answer?.field === "price_ranges" ? answer.value.map((p, i) => ({ id: i + 1, name: p.name, from: rupees(p.from_paise), upTo: p.up_to_paise === p.from_paise ? "" : rupees(p.up_to_paise) })) : [emptyRow([])] };
    case "prices":
      return { kind: "amounts", range: false, rows: answer?.field === "prices" ? answer.value.map((p, i) => ({ id: i + 1, name: p.name, from: rupees(p.paise), upTo: "" })) : [emptyRow([])] };
    default:
      return { kind: "line", text: typeof answer?.value === "string" ? answer.value : "" };
  }
}

const bad = (why: string, more: Omit<Note, "key"> = {}): { ok: false; note: Note } => ({ ok: false, note: { key: `og.err.${why}`, ...more } });
const LETTER = /\p{L}/u;
/** What the API would refuse, said before it is sent; null = nothing. A town or an address needs a letter in it; the person's name is read aloud, so only letters, spaces and . ' - (the API's own rule). */
export function wrongWith({ field, value }: Told): Note | null {
  const short = { key: `og.err.short.${field}` };
  switch (field) {
    case "town":
      return value.length < 2 || !LETTER.test(value) ? short : null;
    case "address_line":
      return value.length < 3 || !LETTER.test(value) ? short : null;
    case "call_back_person":
      return LETTER.test(value) && /^[\p{L}\p{M} .'\u200c\u200d-]+$/u.test(value) ? null : { key: "og.err.letters" };
    case "never_promise":
      return value.some((v) => v.length < 2 || !LETTER.test(v)) ? short : null;
    default:
      return null;
  }
}

const ZEROS = [0x0c66, 0x0966, 0x0ce6]; // the digit 0 of Telugu, Devanagari and Kannada; 1 to 9 follow it
/** A price as shop owners write it: "500/-", "Rs 500", "₹500", "₹ 1,250.50", and Telugu, Hindi or Kannada digits. null = not one amount ("500 600" is never read as 500600). */
export function priceOf(typed: string): number | null {
  const digits = typed.replace(/[\u0c66-\u0c6f\u0966-\u096f\u0ce6-\u0cef]/g, (c) => { const at = c.charCodeAt(0); return String(at - (ZEROS.find((z) => at >= z && at <= z + 9) ?? at)); });
  const amount = digits.trim().replace(/^(?:₹|rs\.?|inr|రూ\.?|रु\.?|रू\.?|ರೂ\.?)\s*/i, "").replace(/\s*(?:\/\s*[-=]?|₹|rs\.?|rupees?|రూపాయలు|రూ\.?|रुपये|रु\.?|ರೂಪಾಯಿ|ರೂ\.?)$/i, "");
  return /\s/.test(amount) ? null : rupeesToPaise(amount, PAISE_MAX);
}

/** The typed answer as the value to confirm. A price nobody had told yet is `prices` when every row has only one amount, else `price_ranges` (a row with one amount then has the same amount twice). */
export function readForm({ field, answer }: Question, form: Form): { ok: true; told: Told } | { ok: false; note: Note } {
  const good = (to: SetupField, value: SetupValue) => {
    const told = { field: to, value } as Told;
    const note = wrongWith(told);
    return note ? ({ ok: false, note } as const) : ({ ok: true, told } as const);
  };
  switch (form.kind) {
    case "line": {
      const value = form.text.trim();
      const longest = LINE_MAX[field] ?? 0;
      return value === "" ? bad("empty") : value.length > longest ? bad("long", { n: longest }) : good(field, value);
    }
    case "lines": {
      const lines = form.text.split("\n").map((l) => l.trim()).filter(Boolean);
      if (lines.length === 0) return bad("empty");
      const [most, longest] = field === "items" ? [LIST_MAX, ITEM_MAX] : [NEVER_MAX, PHRASE_MAX];
      if (lines.length > most) return field === "items" ? bad("many", { n: most }) : bad("too_many");
      if (lines.some((l) => l.length > longest)) return bad("long", { n: longest });
      return good(field, field === "items" ? lines.map((name) => ({ name })) : lines);
    }
    case "hours": {
      if (DAYS.every((d) => form.days[d].closed)) return bad("days");
      const week: Partial<Week> = {};
      for (const day of DAYS) {
        const { closed, open, close } = form.days[day];
        if (!closed && (open === "" || close === "" || open >= close)) return bad("hours", { day });
        week[day] = closed ? null : { open, close };
      }
      return good(field, week as Week);
    }
    case "amounts": {
      const rows = form.rows.filter((r) => `${r.name}${r.from}${r.upTo}`.trim() !== "");
      if (rows.length === 0) return bad("empty");
      if (rows.length > LIST_MAX) return bad("many", { n: LIST_MAX });
      const read: { name: string; from: number; upTo: number }[] = [];
      for (const r of rows) {
        const name = r.name.trim();
        if (name === "") return bad("row");
        const from = priceOf(r.from);
        const upTo = form.range && r.upTo.trim() !== "" ? priceOf(r.upTo) : from;
        if (!from || !upTo) return bad("amount");
        if (from > upTo) return bad("order");
        read.push({ name, from, upTo });
      }
      if (field === "prices" || (!answer && read.every((r) => r.from === r.upTo))) return good("prices", read.map((r) => ({ name: r.name, paise: r.from })));
      return good(field, read.map((r) => ({ name: r.name, from_paise: r.from, up_to_paise: r.upTo })));
    }
  }
}

/** Neighbouring days with the same hours are one line: "Mon–Sat 09:00–19:00", "Sun Closed". */
export function hoursLines(week: Week, t: (key: string) => string): string[] {
  const parts: { from: Weekday; to: Weekday; at: string }[] = [];
  for (const d of DAYS) {
    const h = week[d];
    const at = h ? `${clockWord(h.open)}–${clockWord(h.close)}` : t("sv6.hours.closed");
    const last = parts.at(-1);
    if (last?.at === at) last.to = d;
    else parts.push({ from: d, to: d, at });
  }
  return parts.map((p) => `${t(`sv6.hours.${p.from}`)}${p.to === p.from ? "" : `–${t(`sv6.hours.${p.to}`)}`} ${p.at}`);
}
