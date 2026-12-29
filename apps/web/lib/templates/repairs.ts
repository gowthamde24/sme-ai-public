import { UNCLEAN, type BodyProblem, type NewTemplateCategory, type NewTemplateLanguage } from "./new-template";

// Only the form needs these (it is loaded when somebody opens it): kept apart from the rules, which the page loads at first.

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
