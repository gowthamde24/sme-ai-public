/**
 * A job's own questions and the rule that says whether a lead is good (C1's docs/contracts/qualification.md, behind the API flag QUALIFICATION): the owner writes up to 8 questions (a choice of words, a number,
 * yes or no, a short phrase) and optionally ONE rule over them ("all" or "any" of up to 8 conditions). Code decides qualified, rejected or unclear: never a model. This file is the web's copy of the shapes and of
 * the checks, so a form never sends what the API would refuse (the API and the database check again). Pure.
 */
export const Q_TYPES = ["choice", "number", "yesno", "text"] as const;
export type QType = (typeof Q_TYPES)[number];
export const OPS = ["equals", "in", "at_least", "at_most"] as const;
export type Op = (typeof OPS)[number];
export const LIMITS = { questions: 8, options: 8, conditions: 8, text: 160, option: 40, unit: 12, listed: 8 } as const;
export const NUMBER_RANGE = { min: 0, max: 1_000_000_000 } as const;
const KEY = /^[a-z][a-z0-9_]{0,23}$/;

export type Question = { key: string; text: string; type: QType; options?: string[]; unit?: string; min?: number; max?: number };
export type Value = string | number | boolean;
export type Condition = { question: string; op: Op; value: Value | Value[] };
export type Rule = { match: "all" | "any"; conditions: Condition[] };
export type Qualification = { questions: Question[]; rule: Rule | null };
/** Said by the API for the form; the web keeps the contract's numbers when it is absent. */
export type Result = "qualified" | "rejected" | "unclear";
export const RESULTS: readonly Result[] = ["qualified", "rejected", "unclear"];

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const oneOf = <T extends string>(v: unknown, all: readonly T[]): T | null => (typeof v === "string" && (all as readonly string[]).includes(v) ? (v as T) : null);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

function readQuestion(x: unknown): Question | null {
  if (!isRec(x)) return null;
  const type = oneOf(x.type, Q_TYPES);
  if (!type || typeof x.key !== "string" || !KEY.test(x.key) || typeof x.text !== "string") return null;
  const q: Question = { key: x.key, text: x.text, type };
  if (type === "choice") {
    if (!Array.isArray(x.options) || !x.options.every((o) => typeof o === "string")) return null;
    q.options = x.options as string[];
  }
  if (type === "number") {
    if (typeof x.unit === "string") q.unit = x.unit;
    const min = num(x.min);
    const max = num(x.max);
    if (min !== null) q.min = min;
    if (max !== null) q.max = max;
  }
  return q;
}
function readValue(v: unknown): Value | null {
  return typeof v === "string" || typeof v === "boolean" || (typeof v === "number" && Number.isFinite(v)) ? v : null;
}
function readCondition(x: unknown): Condition | null {
  if (!isRec(x)) return null;
  const op = oneOf(x.op, OPS);
  if (!op || typeof x.question !== "string") return null;
  if (Array.isArray(x.value)) {
    const list = x.value.map(readValue);
    return list.every((v) => v !== null) ? { question: x.question, op, value: list as Value[] } : null;
  }
  const value = readValue(x.value);
  return value === null ? null : { question: x.question, op, value };
}

/** `JobDetail.qualification` as the API sends it: `{questions, rule, limits}`, or null (the job has no questions, or the flag is off, or the job is of another kind). A document that is not in the shape is null. */
export function parseQualification(json: unknown): Qualification | null {
  if (!isRec(json) || !Array.isArray(json.questions)) return null;
  const questions = json.questions.map(readQuestion);
  if (questions.some((q) => q === null)) return null;
  let rule: Rule | null = null;
  if (isRec(json.rule)) {
    const match = oneOf(json.rule.match, ["all", "any"] as const);
    const conditions = Array.isArray(json.rule.conditions) ? json.rule.conditions.map(readCondition) : [];
    if (!match || conditions.length === 0 || conditions.some((c) => c === null)) return null;
    rule = { match, conditions: conditions as Condition[] };
  }
  return { questions: questions as Question[], rule };
}

export type Problem =
  | { code: "too_many_questions" | "too_many_conditions" | "text_short" | "text_long" | "options_few" | "options_many" | "option_long" | "options_same" | "unit_long" | "range" | "condition_question" | "condition_value" | "condition_op" | "key"; at?: number };
export type Checked = { ok: true; doc: Qualification | null } | { ok: false; problem: Problem["code"]; at: number | null };

const fail = (problem: Problem["code"], at: number | null = null): Checked => ({ ok: false, problem, at });

/** What the form may send: the document checked against the contract's closed form. `null` / no questions = clear it. Texts are trimmed; an option list loses empty lines. */
export function checkQualification(input: unknown): Checked {
  if (input === null) return { ok: true, doc: null };
  if (!isRec(input) || !Array.isArray(input.questions)) return fail("key");
  if (input.questions.length === 0) return { ok: true, doc: null };
  if (input.questions.length > LIMITS.questions) return fail("too_many_questions");
  const questions: Question[] = [];
  const seen = new Set<string>();
  for (const [i, raw] of input.questions.entries()) {
    const q = readQuestion(raw);
    if (!q || seen.has(q.key)) return fail("key", i);
    seen.add(q.key);
    const text = q.text.trim().replace(/\s+/g, " ");
    if (text.length < 2) return fail("text_short", i);
    if (text.length > LIMITS.text) return fail("text_long", i);
    const out: Question = { key: q.key, text, type: q.type };
    if (q.type === "choice") {
      const options = (q.options ?? []).map((o) => o.trim()).filter((o) => o !== "");
      if (options.length < 2) return fail("options_few", i);
      if (options.length > LIMITS.options) return fail("options_many", i);
      if (options.some((o) => [...o].length > LIMITS.option)) return fail("option_long", i);
      if (new Set(options.map((o) => o.toLowerCase())).size !== options.length) return fail("options_same", i);
      out.options = options;
    }
    if (q.type === "number") {
      const unit = (q.unit ?? "").trim();
      if ([...unit].length > LIMITS.unit) return fail("unit_long", i);
      if (unit !== "") out.unit = unit;
      const min = q.min ?? NUMBER_RANGE.min;
      const max = q.max ?? NUMBER_RANGE.max;
      if (min < NUMBER_RANGE.min || max > NUMBER_RANGE.max || min > max) return fail("range", i);
      if (q.min !== undefined) out.min = q.min;
      if (q.max !== undefined) out.max = q.max;
    }
    questions.push(out);
  }
  let rule: Rule | null = null;
  if (input.rule !== null && input.rule !== undefined) {
    const parsed = isRec(input.rule) ? { match: oneOf(input.rule.match, ["all", "any"] as const), list: Array.isArray(input.rule.conditions) ? input.rule.conditions.map(readCondition) : [] } : null;
    if (!parsed || !parsed.match || parsed.list.length === 0) return fail("condition_value");
    if (parsed.list.length > LIMITS.conditions) return fail("too_many_conditions");
    for (const [i, c] of parsed.list.entries()) {
      if (!c) return fail("condition_value", i);
      const q = questions.find((x) => x.key === c.question);
      if (!q) return fail("condition_question", i);
      if (!opsFor(q.type).includes(c.op)) return fail("condition_op", i);
      if (c.op === "in") {
        if (!Array.isArray(c.value) || c.value.length === 0 || c.value.length > LIMITS.listed) return fail("condition_value", i);
        if (!c.value.every((v) => valueFits(q, v))) return fail("condition_value", i);
      } else if (Array.isArray(c.value) || !valueFits(q, c.value)) return fail("condition_value", i);
    }
    rule = { match: parsed.match, conditions: parsed.list as Condition[] };
  }
  return { ok: true, doc: { questions, rule } };
}

/** The operators a question of this type may be used with (the contract's table). */
export function opsFor(type: QType): readonly Op[] {
  return type === "yesno" ? ["equals"] : type === "number" ? ["at_least", "at_most", "equals", "in"] : ["in", "equals"];
}
function valueFits(q: Question, v: Value): boolean {
  if (q.type === "yesno") return typeof v === "boolean";
  if (q.type === "number") return typeof v === "number";
  if (q.type === "choice") return typeof v === "string" && (q.options ?? []).some((o) => o.toLowerCase() === v.trim().toLowerCase());
  return typeof v === "string" && v.trim() !== "";
}
