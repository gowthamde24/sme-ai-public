/**
 * What a new WhatsApp message template must look like BEFORE it is saved: the database's own rules (the name, one {{1}} with words before and after, 10 to 1024 characters) said in plain words, so the form
 * never sends what would only come back as "invalid". WhatsApp makes its own check later and may refuse or move a template to another category.
 */
export const NEW_TEMPLATE_LANGUAGES = ["en", "te", "hi", "kn"] as const;
export type NewTemplateLanguage = (typeof NEW_TEMPLATE_LANGUAGES)[number];
export const NEW_TEMPLATE_CATEGORIES = ["utility", "marketing"] as const;
export type NewTemplateCategory = (typeof NEW_TEMPLATE_CATEGORIES)[number];

export const NAME_MAX = 60;
export const BODY_MIN = 10;
export const BODY_MAX = 1024;
export const BLANK = "{{1}}";

export type NewTemplate = { id: string; name: string; language: NewTemplateLanguage; category: NewTemplateCategory; body: string };
export type NameProblem = "name_empty" | "name_shape" | "name_used";
export type BodyProblem = "body_short" | "body_long" | "body_blank" | "body_other" | "body_edge" | "body_braces" | "body_chars";

/** While it is typed: capitals become small letters and spaces become _. Anything else stays, and is said to be wrong. */
export const tidyName = (typed: string): string => typed.toLowerCase().replace(/\s+/g, "_");

export function nameProblem(name: string, language: string, taken: readonly { name: string; language: string }[]): NameProblem | null {
  if (name === "") return "name_empty";
  if (!new RegExp(`^[a-z][a-z0-9_]{0,${NAME_MAX - 1}}$`).test(name)) return "name_shape";
  return taken.some((t) => t.name === name && t.language === language) ? "name_used" : null;
}

// the characters the database refuses in any text (control characters, zero-width and direction marks); a new line and a tab are fine
const UNCLEAN = /[\u0001-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u200b\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]/;

export function bodyProblem(body: string): BodyProblem | null {
  const text = body.trim();
  if (text.length < BODY_MIN) return "body_short";
  if (text.length > BODY_MAX) return "body_long";
  if (UNCLEAN.test(text)) return "body_chars";
  if (!text.includes(BLANK)) return "body_blank";
  const rest = text.split(BLANK);
  if (rest.length > 2 || /\{\{[^{}]*\}\}/.test(rest.join(" "))) return "body_other";
  if (/[{}]{2}/.test(rest.join(" "))) return "body_braces";
  // words (a letter or a number) before and after the blank
  return rest.every((part) => /[\p{L}\p{N}]/u.test(part)) ? null : "body_edge";
}
