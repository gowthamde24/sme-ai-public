import { appDict } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { withItemWords } from "@/lib/packs/item-words";
import type { WorkspacePack } from "@/lib/packs/types";

/** The words of "Contact this lead", in the person's language: the `contact.` strings and the few shared ones (a client part must not import the dictionaries). */
export function contactWords(lang: Lang, pack: Pick<WorkspacePack, "modules" | "labels"> | null = null): Record<string, string> {
  const dict = appDict(lang) as Record<string, string>;
  return withItemWords(Object.fromEntries(Object.entries(dict).filter(([k]) => k.startsWith("contact.") || /^catalogue\.(fromlead|word\.)/.test(k) || k.startsWith("today.lang.") || k === "today.act.working" || k === "today.act.cancel" || k === "today.err.generic")), pack, lang);
}
