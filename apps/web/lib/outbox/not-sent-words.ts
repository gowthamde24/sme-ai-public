import type { Words } from "@/components/v2/app/words";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";

/** Why a message did not go, one sentence per closed word (`chats6.ns.<word>`), for a page that only shows the reason: without the "what to do next" sentences of a chat. Server only. */
export const notSentWords = (lang: Lang): Words => Object.fromEntries(Object.entries(wordsFor(lang, ["chats6.ns."])).filter(([k]) => !k.endsWith(".next")));
