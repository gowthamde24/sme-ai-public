/**
 * What a new WhatsApp message template must look like BEFORE it is saved: the database's own rules (the name; the blanks {{1}} the customer's name, always, {{2}} the business name, {{3}} the visit's day and time, only together with {{2}};
 * 10 to 1024 characters) said in plain words, so the form never sends what would only come back as "invalid". WhatsApp makes its own check later and may refuse or move a template to another category.
 */
export const NEW_TEMPLATE_LANGUAGES = ["en", "te", "hi", "kn"] as const;
export type NewTemplateLanguage = (typeof NEW_TEMPLATE_LANGUAGES)[number];
export const NEW_TEMPLATE_CATEGORIES = ["utility", "marketing"] as const;
export type NewTemplateCategory = (typeof NEW_TEMPLATE_CATEGORIES)[number];

export const NAME_MAX = 60;
export const BODY_MIN = 10;
export const BODY_MAX = 1024;

export type NewTemplate = { id: string; name: string; language: NewTemplateLanguage; category: NewTemplateCategory; body: string };
export type NameProblem = "name_empty" | "name_shape" | "name_used";
export type BodyProblem = "body_short" | "body_long" | "body_chars" | "body_curly" | "body_name" | "body_business" | "body_side" | "body_start" | "body_end";

/** While it is typed: capitals become small letters and spaces become _. Anything else stays, and is said to be wrong. */
export const tidyName = (typed: string): string => typed.toLowerCase().replace(/\s+/g, "_");

export function nameProblem(name: string, language: string, taken: readonly { name: string; language: string }[]): NameProblem | null {
  if (name === "") return "name_empty";
  if (!new RegExp(`^[a-z][a-z0-9_]{0,${NAME_MAX - 1}}$`).test(name)) return "name_shape";
  return taken.some((t) => t.name === name && t.language === language) ? "name_used" : null;
}

// the characters the database refuses in any text (control characters, zero-width and direction marks); a new line and a tab are fine, and so are the joiners Indian scripts need
export const UNCLEAN = /[\u0001-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u200b\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]/;
const EVERY_BLANK = /\{\{[123]\}\}/g;
const SAYS_SOMETHING = /[\p{L}\p{N}]/u;

/**
 * The first thing to put right, in the order a person would do it. {{1}} may stand more than once, as in the database. One rule is stricter than the database's: a full stop alone does not count as words after the last blank,
 * because WhatsApp refuses a message that begins or ends with a blank.
 */
export function bodyProblem(body: string): BodyProblem | null {
  const text = body.trim();
  if (text === "") return "body_short";
  if (UNCLEAN.test(text)) return "body_chars";
  const words = text.split(EVERY_BLANK);
  if (words.some((w) => /[{}]{2}/.test(w))) return "body_curly";
  if (!text.includes("{{1}}")) return "body_name";
  if (text.includes("{{3}}") && !text.includes("{{2}}")) return "body_business";
  if (/\}\}\s*\{\{/.test(text)) return "body_side";
  if (!SAYS_SOMETHING.test(words[0])) return "body_start";
  if (!SAYS_SOMETHING.test(words[words.length - 1])) return "body_end";
  if (text.length < BODY_MIN) return "body_short";
  return text.length > BODY_MAX ? "body_long" : null;
}
