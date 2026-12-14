import type { Address, Field, Speed, Style, TalkLang, TalkOptions, TalkPrefs, TalkVoice, WordsChoice } from "./types";
import { ADDRESSES, DEFAULTS, SPEEDS, WORDS, addressFor } from "./types";

/**
 * The test version of "How it talks to you" (OWNER_TALK_PREFS=mock): a small catalogue of made-up voices (named, two women and two men per language) and the person's choices in ONE cookie of this browser.
 * No sound is made and none is claimed: the preview of a mock answer is only the words of the sample. Pure (the cookie is read and written by source.ts).
 */
const NAMES: Record<TalkLang, Record<"female" | "male", readonly string[]>> = {
  te: { female: ["Ramya", "Kavitha"], male: ["Karthik", "Naveen"] },
  kn: { female: ["Disha", "Chaitra"], male: ["Prakash", "Chetan"] },
  hi: { female: ["Sanya", "Pooja"], male: ["Kabir", "Rohan"] },
  en: { female: ["Janvi", "Sophia"], male: ["Dev", "Aarav"] },
};

export function mockVoices(language: TalkLang): TalkVoice[] {
  return (["female", "male"] as const).flatMap((gender) => NAMES[language][gender].map((name): TalkVoice => ({ id: `${language}-${name.toLowerCase()}`, name, gender, sample: true })));
}

export type MockChoices = { voices: Partial<Record<TalkLang, string>>; style: Style; address: Address; words: WordsChoice; speed: Speed };
export const MOCK_START: MockChoices = { voices: {}, ...DEFAULTS };

/** The four styles of owner-talk-prefs.md: the test mode keeps these (the five more of voice-styles.md come from C1's route, not from the test cookie). */
const TEST_STYLES = ["friendly", "respectful", "very_formal", "short_direct"] as const;
export function mockOptions(language: TalkLang): TalkOptions {
  return { voices: mockVoices(language), style: [...TEST_STYLES], address: addressFor(language, ADDRESSES), words: [...WORDS], speed: [...SPEEDS] };
}

export function mockPrefs(language: TalkLang, c: MockChoices, undoToken: string | null = null, changed: Field[] = []): TalkPrefs {
  const options = mockOptions(language);
  const voice = options.voices.find((v) => v.id === c.voices[language]) ?? options.voices.find((v) => v.gender === "female") ?? null;
  const address = options.address.includes(c.address) ? c.address : DEFAULTS.address;
  return { language, voice, style: c.style, address, words: c.words, speed: c.speed, isDefault: c.style === DEFAULTS.style && address === DEFAULTS.address && c.words === DEFAULTS.words && c.speed === DEFAULTS.speed && c.voices[language] === undefined, options, undoToken, changed };
}

const SAMPLE: Record<TalkLang, Record<(typeof TEST_STYLES)[number], string>> = {
  en: { friendly: "Hi {first_name}! Three new enquiries came in. Want me to call them?", respectful: "Good morning. Three new enquiries have come in. Shall I call them?", very_formal: "Good morning. Three new enquiries have been received. May I place the calls on your behalf?", short_direct: "Three new enquiries. Call them?" },
  te: { friendly: "హాయ్ {first_name}! మూడు కొత్త enquiries వచ్చాయి. కాల్ చెయ్యనా?", respectful: "నమస్కారం. మూడు కొత్త enquiries వచ్చాయండి. కాల్ చెయ్యమంటారా?", very_formal: "నమస్కారం అండీ. మూడు కొత్త ఎంక్వైరీలు వచ్చాయి. మీరు ఒప్పుకుంటే వాళ్ళకి కాల్ చేస్తాను.", short_direct: "మూడు కొత్త enquiries. కాల్ చెయ్యనా?" },
  kn: { friendly: "ಹಾಯ್ {first_name}! ಮೂರು ಹೊಸ ಎನ್‌ಕ್ವೈರೀಸ್ ಬಂದಿವೆ. ಕಾಲ್ ಮಾಡಲಾ?", respectful: "ನಮಸ್ಕಾರ. ಮೂರು ಹೊಸ ಎನ್‌ಕ್ವೈರೀಸ್ ಬಂದಿವೆ. ಕಾಲ್ ಮಾಡಬೇಕಾ?", very_formal: "ನಮಸ್ಕಾರ. ಮೂರು ಹೊಸ ಎನ್‌ಕ್ವೈರೀಸ್ ಬಂದಿವೆ. ನೀವು ಹೇಳಿದರೆ ಅವರಿಗೆ ಕಾಲ್ ಮಾಡ್ತೀನಿ.", short_direct: "ಮೂರು ಹೊಸ ಎನ್‌ಕ್ವೈರೀಸ್. ಕಾಲ್ ಮಾಡಲಾ?" },
  hi: { friendly: "हाय {first_name}! तीन नई enquiries आई हैं। कॉल करूँ?", respectful: "नमस्ते। तीन नई enquiries आई हैं। कॉल कर दूँ?", very_formal: "नमस्कार। तीन नई enquiries आई हैं। आप कहें तो मैं उन्हें कॉल कर दूँगा।", short_direct: "तीन नई enquiries। कॉल करूँ?" },
};
/** The words of the sample (mock only): the style decides the sentence; the others do not change a fixed sentence. */
export const mockSample = (language: TalkLang, style: Style): string => (SAMPLE[language] as Record<string, string>)[style] ?? SAMPLE[language].friendly;

/** The sample with the person's first name where the friendly line greets them ("Hi {first_name}!"): with no name known the greeting is just "Hi!" (the token and its space go). */
export function withFirstName(text: string, first: string | null | undefined): string {
  const name = (first ?? "").trim().split(/\s+/)[0] ?? "";
  return name ? text.replaceAll("{first_name}", name) : text.replaceAll(" {first_name}", "").replaceAll("{first_name}", "");
}
