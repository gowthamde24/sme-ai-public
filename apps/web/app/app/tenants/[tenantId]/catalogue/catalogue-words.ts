import { appDict } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { sellsPhotoItems, withItemWords } from "@/lib/packs/item-words";
import type { WorkspacePack } from "@/lib/packs/types";

/**
 * The words of the catalogue's client parts, in the person's language (a client component must not import the dictionaries: all four would land in the browser bundle): every `catalogue.*` string, the
 * shared refusals and languages of Today, the words the send panel reuses from "Contact this lead", and the menu words. Resolved on the server and handed down as props.
 * A business type with `photo_items` reads its own words ("Add a dish"); `product` says it for an item of that kind when the business type could not be read.
 */
export function catalogueWords(lang: Lang, simple = false, pack: Pick<WorkspacePack, "modules" | "labels"> | null = null, product = sellsPhotoItems(pack)): Record<string, string> {
  const dict = appDict(lang) as Record<string, string>;
  const keep = (k: string) =>
    k.startsWith("catalogue.") || ((simple || product) && (k.startsWith("jobs.pg.cat.") || k.startsWith("jobs.pg.item.") || k === "jobs.pg.more")) || k.startsWith("fields.form.") || k.startsWith("today.err.") || k.startsWith("today.lang.") || k.startsWith("contact.state.") || k.startsWith("contact.record.") ||
    ["today.act.working", "today.act.cancel", "frame.notyet", "nav.item.sarees", "nav.item.m-catalogue", "nav.item.outbox", "contact.keep", "contact.keep.help", "contact.language"].includes(k);
  return withItemWords(Object.fromEntries(Object.entries(dict).filter(([k]) => keep(k))), pack, lang, product);
}
