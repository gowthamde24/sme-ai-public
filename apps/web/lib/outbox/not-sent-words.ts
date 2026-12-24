import type { Words } from "@/components/v2/app/words";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";

/** Why a message did not go, one sentence per closed word (`chats6.ns.<word>`), for a page that only shows the reason: without the "what to do next" sentences of a chat. Server only. */
export const notSentWords = (lang: Lang): Words => {
  const w = wordsFor(lang, ["chats6.ns.", "outbox.reason.not_confirmed"]);
  // the one reason of the outbox that has no chat sentence: nobody has said yet whether this number is a customer
  return { ...Object.fromEntries(Object.entries(w).filter(([k]) => k.startsWith("chats6.ns.") && !k.endsWith(".next"))), "chats6.ns.not_confirmed": w["outbox.reason.not_confirmed"] ?? "" };
};
