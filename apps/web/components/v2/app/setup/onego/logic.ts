import type { Lang } from "@/i18n/lang";
import type { Knows, Week, Weekday } from "@/lib/api/assistant-knows";
import type { SetupAnswer, SetupDraft, SetupField, SetupValue, Refusal } from "@/lib/api/setup-draft";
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
export type ConfirmOutcome = { ok: true; knows: Knows | null } | { ok: false; code: Refusal };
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

/**
 * One question per field in the fixed order. A field without a usable answer is asked as "not told yet" whether or not the API listed it, so an answer that was dropped as odd is not lost in silence. Prices are one question when neither kind
 * was told, one when one was, and two when both were. What the owner already confirmed is not asked again (a second draft after the first expired).
 */
export function questionsOf(draft: SetupDraft, saved: ReadonlySet<SetupField>): Question[] {
  const told = (f: SetupField) => draft.answers.find((a) => a.field === f) ?? null;
  return ORDER.filter((f) => !saved.has(f)).flatMap((field) => {
    const answer = told(field);
    if (!answer && field === "prices") return [];
    if (!answer && field === "price_ranges" && (told("prices") || saved.has("prices"))) return [];
    return [{ field, answer }];
  });
}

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

/** What is wrong with the typed answer: the sentence is `og.err.<why>`. */
export type FormProblem = { ok: false; why: "empty" | "row" | "amount" | "order" | "days" } | { ok: false; why: "many" | "long"; n: number } | { ok: false; why: "hours"; day: Weekday };
export type FormValue = { ok: true; field: SetupField; value: SetupValue };

/** The typed answer as the value to confirm. A price nobody had told yet is `prices` when every row has only one amount, else `price_ranges` (a row with one amount then has the same amount twice). */
export function readForm({ field, answer }: Question, form: Form): FormValue | FormProblem {
  switch (form.kind) {
    case "line": {
      const value = form.text.trim();
      return value === "" ? { ok: false, why: "empty" } : { ok: true, field, value };
    }
    case "lines": {
      const lines = form.text.split("\n").map((l) => l.trim()).filter(Boolean);
      if (lines.length === 0) return { ok: false, why: "empty" };
      const [most, longest] = field === "items" ? [LIST_MAX, ITEM_MAX] : [NEVER_MAX, PHRASE_MAX];
      if (lines.length > most) return { ok: false, why: "many", n: most };
      if (lines.some((l) => l.length > longest)) return { ok: false, why: "long", n: longest };
      return { ok: true, field, value: field === "items" ? lines.map((name) => ({ name })) : lines };
    }
    case "hours": {
      if (DAYS.every((d) => form.days[d].closed)) return { ok: false, why: "days" };
      const week: Partial<Week> = {};
      for (const day of DAYS) {
        const { closed, open, close } = form.days[day];
        if (!closed && (open === "" || close === "" || open >= close)) return { ok: false, why: "hours", day };
        week[day] = closed ? null : { open, close };
      }
      return { ok: true, field, value: week as Week };
    }
    case "amounts": {
      const rows = form.rows.filter((r) => `${r.name}${r.from}${r.upTo}`.trim() !== "");
      if (rows.length === 0) return { ok: false, why: "empty" };
      if (rows.length > LIST_MAX) return { ok: false, why: "many", n: LIST_MAX };
      const read: { name: string; from: number; upTo: number }[] = [];
      for (const r of rows) {
        const name = r.name.trim();
        if (name === "") return { ok: false, why: "row" };
        const from = rupeesToPaise(r.from, PAISE_MAX);
        const upTo = form.range && r.upTo.trim() !== "" ? rupeesToPaise(r.upTo, PAISE_MAX) : from;
        if (!from || !upTo) return { ok: false, why: "amount" };
        if (from > upTo) return { ok: false, why: "order" };
        read.push({ name, from, upTo });
      }
      if (field === "prices" || (!answer && read.every((r) => r.from === r.upTo))) return { ok: true, field: "prices", value: read.map((r) => ({ name: r.name, paise: r.from })) };
      return { ok: true, field, value: read.map((r) => ({ name: r.name, from_paise: r.from, up_to_paise: r.upTo })) };
    }
  }
}

/** Neighbouring days with the same hours are one line: "Mon–Sat 09:00–19:00", "Sun Closed". */
export function hoursLines(week: Week, t: (key: string) => string): string[] {
  const parts: { from: Weekday; to: Weekday; at: string }[] = [];
  for (const d of DAYS) {
    const h = week[d];
    const at = h ? `${h.open}–${h.close}` : t("sv6.hours.closed");
    const last = parts.at(-1);
    if (last?.at === at) last.to = d;
    else parts.push({ from: d, to: d, at });
  }
  return parts.map((p) => `${t(`sv6.hours.${p.from}`)}${p.to === p.from ? "" : `–${t(`sv6.hours.${p.to}`)}`} ${p.at}`);
}
