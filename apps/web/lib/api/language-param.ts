/**
 * The query the API takes on the connector, lead-source and chat-channel routes (C1 #1297: `?language=te|hi|kn`; the guides come back in that language, English where a sentence has no translation). "" for English and for
 * anything else, so the API answers in English exactly as before. Pure on purpose: these API modules are imported by client components too, so none may read the request here; the SERVER caller passes the language.
 */
export const languageParam = (lang: string | undefined): string => (lang === "te" || lang === "hi" || lang === "kn" ? `?language=${lang}` : "");
