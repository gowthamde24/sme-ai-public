import { labelIn } from "./text";
import { hasModule } from "./has";
import { withModuleWords } from "./module-words";
import type { WorkspacePack } from "./types";

/** The module of a business type that shows items with photos in its own words (a dish, a vehicle, an item) and not the saree catalogue. Code asks for this module, never for a business type. */
export const PHOTO_ITEMS = "photo_items";
export const sellsPhotoItems = (pack: Pick<WorkspacePack, "modules"> | null | undefined): boolean => hasModule(pack, PHOTO_ITEMS);

/** "a dish", "an item": the English words of the business types are plain nouns, so the first letter decides. */
const withArticle = (noun: string): string => `${/^[aeiou]/i.test(noun) ? "an" : "a"} ${noun}`;

/**
 * The words of the photo catalogue for a business type with `photo_items` (25 Dec 2026): every `some.key@photo_items` takes the place of `some.key`, and `{item}`, `{items}` and `{an_item}` in it become the business type's own word (`word.item`,
 * `word.items`), or the neutral one of the string store (`catalogue.word.*`) in a language the business type has no word in. For every other workspace the words come back as they were, without the variants: a saree shop reads exactly what it read before.
 * `on` says it when the pack is not at hand (an item that is of the new kind).
 */
export function withItemWords(words: Record<string, string>, pack: Pick<WorkspacePack, "modules" | "labels"> | null | undefined, lang: string, on = sellsPhotoItems(pack)): Record<string, string> {
  const plain = (w: Record<string, string>) => Object.fromEntries(Object.entries(w).filter(([k]) => !k.endsWith(`@${PHOTO_ITEMS}`) && !k.startsWith("catalogue.word.")));
  if (!on) return plain(words);
  const own = (key: string): string | undefined => {
    const w = lang === "en" ? labelIn(pack?.labels ?? {}, key, "en") : pack?.labels[lang]?.[key] ? labelIn(pack.labels, key, lang) : undefined;
    return w ? (lang === "en" ? w.toLowerCase() : w) : undefined;
  };
  const one = own("word.item") ?? words["catalogue.word.item"] ?? "item";
  const noun: Record<string, string> = {
    item: one,
    items: own("word.items") ?? words["catalogue.word.items"] ?? "items",
    an_item: own("word.item") ? (lang === "en" ? withArticle(one) : one) : (words["catalogue.word.an_item"] ?? "an item"),
  };
  const out = plain(withModuleWords(words, { modules: [PHOTO_ITEMS] }));
  // only the variants: another word's own {item} is filled where it is drawn
  for (const key of Object.keys(out)) if (`${key}@${PHOTO_ITEMS}` in words) out[key] = out[key].replace(/\{(an_item|items|item)\}/g, (_, n: string) => noun[n]);
  return out;
}
