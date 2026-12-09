import { cookies } from "next/headers";

import { LANG_COOKIE, readLang } from "@/i18n/preferences";

/**
 * The language of the person asking, as the query the API takes on the connector, lead-source and chat-channel routes (C1 #1297: `?language=te|hi|kn`; the guides come back in that language, English where a sentence has no
 * translation). "" for English, for no request (a test, a build) and for anything unreadable: then the API answers in English, exactly as before. SERVER ONLY.
 */
export async function languageQuery(): Promise<string> {
  try {
    const lang = readLang((await cookies()).get(LANG_COOKIE)?.value);
    return lang === "en" ? "" : `?language=${lang}`;
  } catch {
    return "";
  }
}
