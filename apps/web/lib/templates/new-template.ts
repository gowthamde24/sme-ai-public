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
const UNCLEAN = /[\u0001-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u200b\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]/;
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

/** The polite words a repair writes, in the MESSAGE's language (data, not screen words). */
export const REPAIR_WORDS: Record<NewTemplateLanguage, { hello: string; name: string; thanks: string; business: string }> = {
  en: { hello: "Hello", name: "Hello {{1}},", thanks: "Thank you.", business: "{{2}} looks forward to seeing you." },
  te: { hello: "నమస్తే", name: "నమస్తే {{1}} గారు,", thanks: "థాంక్యూ.", business: "{{2}} లో మీ కోసం ఎదురుచూస్తుంటాం." },
  hi: { hello: "नमस्ते", name: "नमस्ते {{1}} जी,", thanks: "धन्यवाद।", business: "{{2}} में आपका इंतज़ार रहेगा।" },
  kn: { hello: "ನಮಸ್ಕಾರ", name: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ,", thanks: "ಥ್ಯಾಂಕ್ಸ್.", business: "{{2}} ನಲ್ಲಿ ನಿಮಗಾಗಿ ಕಾಯುತ್ತಿರುತ್ತೇವೆ." },
};
// a greeting that is already there takes the name; it is not said twice
const GREETING = /^(?:hello|hi|dear|namaste|నమస్తే|నమస్కారం|నమస్కారమండి|हेलो|नमस्ते|नमस्कार|ನಮಸ್ಕಾರ|ನಮಸ್ತೆ|ಹಲೋ|హలో)(?=[\s,!.]|$)[\s,!.]*/iu;

/** One tap puts one problem right. Too short and too long have no repair: only the person knows the words. */
export function repairBody(problem: BodyProblem, body: string, language: NewTemplateLanguage): string {
  const text = body.trim();
  const say = REPAIR_WORDS[language];
  const closed = /[.!?।,:;]$/.test(text) ? text : `${text}.`; // the sentence before is ended first
  switch (problem) {
    case "body_name":
      return `${say.name} ${text.replace(GREETING, "")}`;
    case "body_business":
      return `${closed}\n${say.business}`;
    case "body_side":
      return text.replace(/\}\}\s*\{\{/g, "}}, {{");
    case "body_start":
      return `${say.hello} ${text}`;
    case "body_end":
      return `${closed} ${say.thanks}`;
    case "body_curly":
      // the three blanks stay, any other {{...}} and every loose pair goes
      return text
        .split(/(\{\{[123]\}\})/)
        .map((w, i) => (i % 2 ? w : w.replace(/\{\{[^{}]*\}\}/g, "").replace(/[{}]{2,}/g, "")))
        .join("");
    case "body_chars":
      return text.replace(new RegExp(UNCLEAN.source, "g"), "");
    default:
      return body;
  }
}

// words that make a message an offer in WhatsApp's eyes (and one that only people who agreed to offers may get)
const OFFER = /\b(?:offers?|discounts?|sale|deals?|coupons?|cashback|new arrivals?|new stock|new collection)\b|\d\s?%|ఆఫర్|డిస్కౌంట్|తగ్గింపు|కొత్త స్టాక్|కొత్తవి|ऑफ\u093c?र|डिस्काउंट|छूट|नया स्टॉक|ಆಫರ್|ಡಿಸ್ಕೌಂಟ್|ರಿಯಾಯಿತಿ|ಹೊಸ ಸ್ಟಾಕ್/iu;
/** The category the form proposes; the person sees it in plain words and can change it. */
export const likelyCategory = (body: string): NewTemplateCategory => (OFFER.test(body.normalize("NFC")) ? "marketing" : "utility");

/** A free name to start with, so nobody has to invent one: my_offer, then my_offer_2, ... */
export function freeName(base: string, used: ReadonlySet<string>): string {
  let name = base;
  for (let n = 2; used.has(name); n += 1) name = `${base}_${n}`;
  return name;
}
