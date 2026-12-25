import { describe, expect, it } from "vitest";

import { catalogueWords } from "@/app/app/tenants/[tenantId]/catalogue/catalogue-words";
import { contactWords } from "@/app/app/tenants/[tenantId]/leads/[leadId]/contact-words";
import { appDict } from "@/i18n/app";

import { sellsPhotoItems, withItemWords } from "./item-words";

const pack = (item: string, items: string, modules = ["catalogue", "photo_items"]) => ({ modules, labels: { en: { "word.item": item, "word.items": items } } });
const SAREES = { modules: ["catalogue", "quotes"], labels: { en: { "word.item": "Saree", "word.items": "Sarees" } } };
const LANGS = ["en", "te", "hi", "kn"] as const;
/** A word of the saree shop, in each language. */
const SAREE = /saree|sari\b|fabric|zari|చీర|साड़ी|साडी|ಸೀರೆ/i;

describe("the photo catalogue in a business type's own words", () => {
  it("a saree shop reads exactly what the string store says, and never gets the other words", () => {
    for (const lang of LANGS)
      for (const simple of [false, true]) {
        const dict = appDict(lang) as Record<string, string>;
        const words = catalogueWords(lang, simple, SAREES);
        expect(words).toEqual(catalogueWords(lang, simple));
        expect(Object.keys(words).filter((k) => k.includes("@") || k.startsWith("catalogue.word."))).toEqual([]);
        for (const [k, v] of Object.entries(words)) expect(v, k).toBe(dict[k]);
      }
  });

  it("a restaurant adds a dish, a dealer a vehicle, a shop an item", () => {
    expect(catalogueWords("en", true, pack("Dish", "Dishes"))["catalogue.add"]).toBe("Add a dish");
    expect(catalogueWords("en", true, pack("Dish", "Dishes"))["jobs.pg.cat.st.all"]).toBe("all dishes");
    expect(catalogueWords("en", true, pack("Vehicle", "Vehicles"))["catalogue.empty.title"]).toBe("Add your first vehicle");
    expect(catalogueWords("en", true, pack("Item", "Items"))["catalogue.new.title"]).toBe("Add an item");
    expect(contactWords("en", pack("Property", "Properties"))["catalogue.fromlead"]).toBe("Send a property");
    expect(contactWords("en", SAREES)["catalogue.fromlead"]).toBe("Send a saree");
  });

  it("no language is left with a hole or, on the screens a person sees, with a word about sarees", () => {
    // the closed lists of the saree form (its fabrics, zari, border and occasions) are never drawn for these items
    const saree = /^catalogue\.(fabric|zari|occasion)\.|^catalogue\.(field|filter)\.(fabric|zari|border|occasions?)$|^catalogue\.(err\.(fabric|zari)|form\.(border|occasions)\.help|f\.any_occasion)$|^jobs\.pg\.item\.(line|zari|noname|more\.sub|effect\..*|colours.*)$|^jobs\.pg\.cat\.fab\.any$/;
    for (const lang of LANGS) {
      const words = catalogueWords(lang, true, pack("Dish", "Dishes"));
      for (const [k, v] of Object.entries(words)) {
        if (k.startsWith("catalogue.") || k.startsWith("jobs.pg.")) expect(v, `${lang}:${k}`).not.toMatch(/\{(an_item|items?)\}/);
        if (!saree.test(k)) expect(v, `${lang}:${k}`).not.toMatch(SAREE);
      }
    }
  });

  it("a business type's own word in the person's language is used, else the neutral one", () => {
    const words = { "a@photo_items": "{an_item}", a: "saree", "catalogue.word.item": "ఐటమ్", "catalogue.word.items": "ఐటమ్స్", "catalogue.word.an_item": "ఐటమ్" };
    expect(withItemWords(words, pack("Dish", "Dishes"), "te").a).toBe("ఐటమ్");
    expect(withItemWords(words, { modules: ["photo_items"], labels: { en: {}, te: { "word.item": "వంటకం" } } }, "te").a).toBe("వంటకం");
  });

  it("asks for the module and nothing else", () => {
    expect(sellsPhotoItems(pack("Item", "Items"))).toBe(true);
    expect(sellsPhotoItems(SAREES)).toBe(false);
    expect(sellsPhotoItems(null)).toBe(false);
  });
});
