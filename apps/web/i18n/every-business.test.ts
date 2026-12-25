import { describe, expect, it } from "vitest";

import app from "./strings/app.json";

/**
 * Stack19 is for every business, not only shops (owner, 25 Dec 2026): a sentence that everybody sees says "business", never "shop" or "saree". What may still say it belongs to a business type or to a tool only that type has:
 * the photo catalogue and the saree quotation tools, the shop buyers that the lead finder looks for, the samples of one business type, and the address of an online store.
 */
const OF_A_TYPE = /@|^catalogue\.|^help\.(guide|tip)\.catalogue|^jobs\.pg\.|^setup\.|^ls\.|^prod\.|^enq\.|^rev\.|^preview\.|^cn\.|^vc\.cv\.|^lf\.|^rtl\.|^sw\.|^lsrc\.|^jobs\.new\.sug\.saree$|^emp\.copy\.ex\.(info|bulk)$|^gs\.sell\.ph\.pricelist$|^pl\.columns_help$|^og\.tell\.example$/;
const OF_THE_FINDER = /^jobs\.(line\.radius|f\.radius|f\.results_per_search|opt\.results_per_search\.|finds\.(shop_size|what_they_sell)|rnum\.shops|rd\.shop_contacted|new\.excl\.prospect|tell\.asks\.researcher)/;
const WORD = { en: /\b(shops?|sarees?|showroom)\b/i, te: /షాప|చీర|షోరూమ్/, hi: /दुकान|साड़ी|शॉप|शोरूम/, kn: /ಅಂಗಡಿ|ಶಾಪ್|ಸೀರೆ|ಶೋರೂಮ್/ } as const;

describe("the app's words fit every business", () => {
  it("no general sentence says shop or saree, in any language", () => {
    const wrong: string[] = [];
    for (const [key, entry] of Object.entries(app as unknown as Record<string, Record<string, string>>)) {
      if (OF_A_TYPE.test(key) || OF_THE_FINDER.test(key)) continue;
      for (const [lang, word] of Object.entries(WORD)) if (word.test(entry[lang].replaceAll("{shop}", ""))) wrong.push(`${key} (${lang})`);
    }
    expect(wrong).toEqual([]);
  });
});
