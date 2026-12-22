import type { Lang } from "@/i18n/lang";

import data from "./examples.json";
import type { ExampleField, Examples } from "./types";

export { EXAMPLE_FIELDS, PLACED_FIELDS, type ExampleField, type Examples } from "./types";

/**
 * The greyed examples in empty boxes, by business type (pack code) and language: the SERVER half. The texts are the planner's file (reports/examples-by-business-type.json), copied here as `examples.json`:
 * `{ <pack code> | "default": { <field>: { en, te, hi, kn } } }`. Server code only (a page, a server action): a page resolves the one string a box needs and passes it to its client component, so the whole file never goes to the browser.
 */
type Entry = Partial<Record<Lang, string>>;
type Data = Record<string, Partial<Record<string, Entry>>>;
const DATA = data as unknown as Data;

/** The word an example starts with, in the language it is written in: the SAME short words the planner's file uses, so an added word looks like the file's own (the brief said ఉదాహరణ / उदाहरण / ಉದಾಹರಣೆ; the file chose the spoken short forms). */
export const EXAMPLE_WORD: Record<Lang, string> = { en: "Example:", te: "ఉదా:", hi: "जैसे:", kn: "ಉದಾ:" };
/** The example words a text may already start with: the full words above and the short ones the planner's file uses ("ఉదా:", "जैसे:", "ಉದಾ:"), with or without a space before the colon. */
const STARTS_RE = /^(example|e\.g\.?|ఉదాహరణ|ఉదా|उदाहरण|उदा|जैसे|ಉದಾಹರಣೆ|ಉದಾ)\s*:/iu;

/** te, hi and kn are not yet read by the owner (planner, 22 Dec 2026): a marker only, no behaviour difference. */
export const EXAMPLE_REVIEW: Record<Lang, "approved" | "needs-review"> = { en: "approved", te: "needs-review", hi: "needs-review", kn: "needs-review" };

/** The ONE place the "Example:" word is added: a text that already starts with an example word (any language) is kept as it is, so the word is never there twice. Empty stays empty. */
export function withExampleWord(text: string, lang: Lang): string {
  const s = text.trim();
  if (s === "") return "";
  if (STARTS_RE.test(s)) return s;
  return `${EXAMPLE_WORD[lang]} ${s}`;
}

const raw = (key: string, field: ExampleField, lang: Lang): string | null => {
  if (key.startsWith("_")) return null; // "_uses_default", notes: not a business type
  const entry = Object.hasOwn(DATA, key) ? DATA[key]?.[field] : undefined;
  const text = entry?.[lang];
  return typeof text === "string" && text.trim() !== "" ? text : null;
};

/**
 * The example for one box: the business type's own text, else (`fallback`, when the page has a better one of its own, e.g. What you sell's name by style) that, else the "default" entry's, else null (no placeholder).
 * Always with the "Example:" word once. `packId` null = the business type is not known.
 */
export function exampleFor(packId: string | null | undefined, field: ExampleField, lang: Lang, opts: { fallback?: string | null } = {}): string | null {
  const own = packId && packId !== "default" ? raw(packId, field, lang) : null;
  const text = own ?? (opts.fallback && opts.fallback.trim() !== "" ? opts.fallback : null) ?? raw("default", field, lang);
  return text === null ? null : withExampleWord(text, lang);
}

/** Several fields at once, for one component: only the fields that have a text are in the result. */
export function examplesFor(packId: string | null | undefined, fields: readonly ExampleField[], lang: Lang): Examples {
  const out: Examples = {};
  for (const f of fields) {
    const text = exampleFor(packId, f, lang);
    if (text !== null) out[f] = text;
  }
  return out;
}

/** One field in every language (the greeting box is written per call language, whatever the app's language is). */
export function exampleByLang(packId: string | null | undefined, field: ExampleField, langs: readonly Lang[]): Partial<Record<Lang, string>> {
  const out: Partial<Record<Lang, string>> = {};
  for (const l of langs) {
    const text = exampleFor(packId, field, l);
    if (text !== null) out[l] = text;
  }
  return out;
}

/** map_link: exported for the setup wizard, placed on no normal page. Its example is a dummy address that does not open: if it is ever shown, it is TEXT only, never a link (no <a>, no linkify). */
export const MAP_LINK_IS_TEXT_ONLY = true;

/** The pack codes the file has (for the tests and the report). */
export const examplePacks = (): string[] => Object.keys(DATA).filter((k) => !k.startsWith("_") && k !== "default");
