import { describe, expect, it } from "vitest";

import { readSaid, severalIn } from "./say";
import { manyIn } from "./say-many";

const read = (said: string) => manyIn(said)?.items.map((x) => [x.form.name, x.form.price]);
const parts = (said: string) => { const r = manyIn(said); return r && { items: r.items.map((x) => x.form.name), left: r.left }; };

/** Every word that was said is in a product or named as left out. */
const seen = (said: string) => {
  const r = manyIn(said);
  const all = [...(r?.items.map((x) => x.said) ?? []), ...(r?.left ?? [])].join(" ");
  for (const w of said.replace(/(^|\s)[\d०-९]{1,2}[.)](?=\s)/g, " ").match(/[\p{L}\p{M}]{2,}/gu) ?? []) if (!["and", "और", "మరియు", "ಮತ್ತು"].includes(w)) expect(all, said).toContain(w);
  expect(r?.again).toEqual(r?.left);
};

describe("several products in one breath", () => {
  it.each([
    ["Dharmavaram pattu saree 9000 rupees, maroon, 3 in stock. Cotton saree 800 rupees and Gadwal saree 4500 rupees.", ["Dharmavaram pattu saree", "Cotton saree", "Gadwal saree"]],
    ["ధర్మవరం పట్టు చీర 9000 రూపాయలు, ఎరుపు, స్టాక్ 3. కాటన్ చీర 800 రూపాయలు మరియు గద్వాల్ చీర 4500 రూపాయలు", ["ధర్మవరం పట్టు చీర", "కాటన్ చీర", "గద్వాల్ చీర"]],
    ["धर्मावरम साड़ी नौ हजार रुपये, लाल, 3 स्टॉक में। कॉटन साड़ी आठ सौ रुपये और गढ़वाल साड़ी 4500 रुपये", ["धर्मावरम साड़ी", "कॉटन साड़ी", "गढ़वाल साड़ी"]],
    ["ಧರ್ಮಾವರಂ ಸೀರೆ 9000 ರೂಪಾಯಿ, ಕೆಂಪು, 3 ಸ್ಟಾಕ್ ಇದೆ. ಕಾಟನ್ ಸೀರೆ 800 ರೂಪಾಯಿ ಮತ್ತು ಗದ್ವಾಲ್ ಸೀರೆ 4500 ರೂಪಾಯಿ", ["ಧರ್ಮಾವರಂ ಸೀರೆ", "ಕಾಟನ್ ಸೀರೆ", "ಗದ್ವಾಲ್ ಸೀರೆ"]],
  ])("the owner's own example, colour and stock with their saree: %s", (said, names) => {
    const r = manyIn(said);
    expect(r?.items.map((x) => [x.form.name, x.form.price, x.form.count])).toEqual([[names[0], "9000", "3"], [names[1], "800", ""], [names[2], "4500", ""]]);
    expect([r?.left, r?.again]).toEqual([[], []]);
    if (said.startsWith("Dh")) expect(r?.items[0].form.colours).toEqual(["maroon"]);
  });
  it.each<[string, [string, string][]]>([
    ["Cotton saree 800 rupees Gadwal saree 4500 rupees", [["Cotton saree", "800"], ["Gadwal saree", "4500"]]],
    ["సబ్బు 50 రూపాయలు షాంపూ 60 రూపాయలు", [["సబ్బు", "50"], ["షాంపూ", "60"]]],
    ["साबुन 50 रुपये शैंपू 60 रुपये", [["साबुन", "50"], ["शैंपू", "60"]]],
    ["ಸೋಪು 50 ರೂಪಾಯಿ ಶಾಂಪೂ 60 ರೂಪಾಯಿ", [["ಸೋಪು", "50"], ["ಶಾಂಪೂ", "60"]]],
    ["Cotton saree 800\nGadwal saree 4500", [["Cotton saree", "800"], ["Gadwal saree", "4500"]]],
    ["Cotton saree Rs. 800. Gadwal saree Rs. 4,500.", [["Cotton saree", "800"], ["Gadwal saree", "4500"]]],
    ["Cotton saree, 800 rupees, red, Gadwal saree, 4500 rupees, gold", [["Cotton saree", "800"], ["Gadwal saree", "4500"]]],
    ["Cotton saree one hundred and fifty rupees and silk saree two thousand five hundred rupees", [["Cotton saree", "150"], ["silk saree", "2500"]]],
    ["We have cotton saree for 800 rupees and Gadwal saree for 4500 rupees", [["cotton saree", "800"], ["Gadwal saree", "4500"]]],
    ["Cement 50 kg 380 rupees and steel 8 mm 60 rupees", [["Cement 50 kg", "380"], ["steel 8 mm", "60"]]],
    ["Sugar 45 rupees, salt and pepper 50 rupees", [["Sugar", "45"], ["salt and pepper", "50"]]],
    ["Saree 800 rupees, red and gold silk saree 4500 rupees", [["Saree", "800"], ["red and gold silk saree", "4500"]]],
  ])("%s", (said, want) => {
    expect(read(said)).toEqual(want);
    expect(manyIn(said)?.left).toEqual([]);
  });

  // a price is never guessed: the unclear piece is left out whole and named, the clear one stays
  it.each([
    "Saree 400 and 450 rupees", "Saree 400 to 450 rupees", "Cotton saree 800, 900 rupees", "Shirt MRP 500, offer 450 rupees", "Shirt 800 rupees, wholesale 700 rupees", "Shirt small 100 rupees, large 150 rupees", "Shirt 500 rupees, large, 600 rupees",
    "Cotton saree 800 rupees. Now 700 rupees", "Shirt 500 rupees, with tie 600 rupees", "Soap 100 rupees for 5 pieces", "Socks 2 for 100 rupees", "Saree 1.500 rupees", "Rice two thousand, five hundred rupees", "Rice 60 rupees under 70 rupees",
    "చీర 400 నుంచి 450 రూపాయలు", "చీర 400 లేదా 450 రూపాయలు", "साड़ी 400 से 450 रुपये", "साड़ी 400 या 450 रुपये", "ಸೀರೆ 400 ರಿಂದ 450 ರೂಪಾಯಿ", "ಸೀರೆ 400 ಅಥವಾ 450 ರೂಪಾಯಿ", "Pipe 110", "Rice 60 kg", "Silk dhoti",
    "Milk 30 rupees half litre", "Rice 1250 rupees 25 kg", "Shirt 800 rupees, today 700 rupees", "Shirt 800 rupees, same shirt in silk 900 rupees", "చీర 800 రూపాయలు, హోల్‌సేల్ 700 రూపాయలు", "साड़ी 800 रुपये, थोक 700 रुपये", "ಸೀರೆ 800 ರೂಪಾಯಿ, ಹೋಲ್‌ಸೇಲ್ 700 ರೂಪಾಯಿ",
  ])("left out beside two clear ones: %s", (said) => {
    for (const text of [`${said}. Dal 90 rupees. Sugar 45 rupees`, `Dal 90 rupees, sugar 45 rupees. ${said}`]) {
      const r = manyIn(text);
      expect(r?.items.map((x) => x.form.price), text).toEqual(["90", "45"]);
      expect(r?.left, text).toEqual([said]);
      expect(r?.again, text).toEqual([said]);
    }
  });
  it("whose price it is cannot be said: nothing is read", () => {
    for (const said of ["Small 100 rupees large 150 rupees", "800 rupees cotton saree 4500 rupees gadwal saree", "Cotton saree 800 rupees 3 in stock Gadwal saree 4500 rupees 2 in stock"]) expect(parts(said), said).toEqual({ items: [], left: [said] });
    expect(parts("Rice, 60 rupees dal, 90 rupees sugar. Tea 20 rupees")?.items).toEqual(["Tea"]);
  });
  it("one product is not taken apart; at most twenty come back, the rest is named", () => {
    for (const said of ["Kanjivaram silk saree, 8,500 rupees, red and green, 4 in stock.", "Paint 1200 rupees, no, 1500 not 1200", "Salt and pepper 50 rupees", "Cement bag", "Cotton saree 800 rupees, no, 900 rupees. Dal 90 rupees"]) expect(manyIn(said), said).toBeNull();
    const r = manyIn(Array.from({ length: 23 }, (_, i) => `Item${"abcdefghijklmnopqrstuvw"[i]}x ${100 + i} rupees`).join("\n"));
    expect(r?.items).toHaveLength(20);
    expect(r?.again).toHaveLength(3);
  });
  // the independent review of 24 Dec 2026: what is not exactly "name, one price, known details" is left out and named
  it.each<[string, [string, string][]]>([
    ["चीनी 45 रुपये, दाल 90 स्टॉक नहीं चावल 60 रुपये", [["चीनी", "45"]]],
    ["పప్పు 45 రూపాయలు, చక్కెర 90 స్టాక్ లేదు బియ్యం 60 రూపాయలు", [["పప్పు", "45"]]],
    ["ಬೇಳೆ 45 ರೂಪಾಯಿ, ಸಕ್ಕರೆ 90 ಸ್ಟಾಕ್ ಇಲ್ಲ ಅಕ್ಕಿ 60 ರೂಪಾಯಿ", [["ಬೇಳೆ", "45"]]],
    ["Dal 45 rupees, sugar 90 no stock rice 60 rupees", [["Dal", "45"]]],
    ["Dal 90 rupees basmati 3 in stock, sugar 45 rupees", [["sugar", "45"]]],
    ["Rice, dal, 60 rupees. Sugar 45 rupees", [["Sugar", "45"]]],
    ["60 rupees\nrice\n90 rupees\ndal", []],
    ["60 rupees rice\ndal 90 rupees\nsugar 45 rupees", []],
    ["Sugar 45 rupees\n60 rupees rice\ndal 90 rupees", [["Sugar", "45"], ["dal", "90"]]],
    ["60 rupees rice, 90 rupees dal, 45 rupees sugar", [["rice", "60"], ["dal", "90"], ["sugar", "45"]]],
    ["Rice 60 rupees dal 90 rupees sugar", []],
    ["Dal 70 rupees, sugar 90 rupees salt and pepper 50 rupees", [["Dal", "70"]]],
    ["दाल 70 रुपये, चीनी 90 रुपये नमक और मिर्च 50 रुपये", [["दाल", "70"]]],
    ["Soap 60 rupees, 90, rice 45 rupees", [["rice", "45"]]],
    ["Soap 60 rupees, 90 rice 45 rupees, dal 70 rupees", [["dal", "70"]]],
    ["Shirt 500 rupees for kids 300 rupees, dal 70 rupees", [["dal", "70"]]],
    ["साबुन, का दाम 60 रुपये, चावल 45 रुपये", [["चावल", "45"]]],
    ["90 rupees salt and pepper, 60 rupees rice, 45 rupees dal", [["rice", "60"], ["dal", "45"]]],
    ["Salt and pepper 305 to 320 rupees; salt and pepper 402 rupees; dal 70 rupees", [["dal", "70"]]],
    ["Belt 774 rupees silk saree 866 rupees cement bag wholesale 1011 rupees. Dal 70 rupees", [["Dal", "70"]]],
    ["Soap Rs 317 and 328 rupees rice 482 rupees dal now 869 rupees. Sugar 70 rupees", [["Sugar", "70"]]],
    ["Sugar 357 rupees. Belt and sugar 1076 rupees. Dal 70 rupees", [["Dal", "70"]]],
    ["Good quality 182 rupees soap 228 rupees shirt 511 rupees. Dal 70 rupees", [["Dal", "70"]]],
    ["Soap Rs. 348, 637, dal Rs. 70, soap 1112 rupees", [["dal", "70"]]],
    ["Pattu saree 9000 rupees, maroon and gold, 3 in stock. Cotton saree 800 rupees", [["Pattu saree", "9000"], ["Cotton saree", "800"]]],
    ["చీర 900 రూపాయలు, ఎరుపు మరియు నీలం. పప్పు 70 రూపాయలు", [["చీర", "900"], ["పప్పు", "70"]]],
    ["Sugar 90 rupees 17 in stock salt and pepper, 985 rupees. Dal 70 rupees", [["Dal", "70"]]],
    ["Good quality soap 459 rupees. Soap 490 rupees. Dal 70 rupees", [["Dal", "70"]]],
    ["Sugar, ninety rupees, 371 M8 bolt 513 rupees each. Dal 70 rupees", [["Dal", "70"]]],
    ["1. Rice 60 rupees\n2. Dal 90 rupees\n3. Sugar 45 rupees", [["Rice", "60"], ["Dal", "90"], ["Sugar", "45"]]],
    ["1) చక్కెర 45 రూపాయలు\n2) పప్పు 90 రూపాయలు", [["చక్కెర", "45"], ["పప్పు", "90"]]],
    ["१. चीनी 45 रुपये\n२. दाल 90 रुपये", [["चीनी", "45"], ["दाल", "90"]]],
    ["1. Rice 60 rupees 2. Dal 90 rupees", [["Rice", "60"], ["Dal", "90"]]],
    ["- Rice 60 rupees\n- Dal 90 rupees", [["Rice", "60"], ["Dal", "90"]]],
    ["Rice 60 rupees. Rice 65 rupees. Dal 90 rupees", [["Dal", "90"]]],
    ["Rice 60 rupees. Rice 65 to 70 rupees. Dal 90 rupees", [["Dal", "90"]]],
  ])("the review: %s", (said, want) => {
    expect(read(said)).toEqual(want);
    seen(said);
  });
  it.each([
    "with blouse 900 rupees", "delivery 50 rupees", "home delivery 50 rupees", "dealers 700 rupees", "total 1700 rupees", "both 1700 rupees", "sale 700 rupees", "online 750 rupees", "very good quality 900 rupees", "cost 600 rupees", "stitching 200 rupees",
    "బ్లౌజ్‌తో 900 రూపాయలు", "డెలివరీ 50 రూపాయలు", "డీలర్లకు 700 రూపాయలు", "మొత్తం 1700 రూపాయలు", "రెండూ 1700 రూపాయలు", "సేల్ 700 రూపాయలు", "ఆన్‌లైన్ 750 రూపాయలు", "చాలా మంచి క్వాలిటీ 900 రూపాయలు",
    "ब्लाउज के साथ 900 रुपये", "डिलीवरी 50 रुपये", "डीलर 700 रुपये", "कुल 1700 रुपये", "दोनों 1700 रुपये", "सेल 700 रुपये", "ऑनलाइन 750 रुपये", "बहुत अच्छी क्वालिटी 900 रुपये",
    "ಬ್ಲೌಸ್ ಜೊತೆ 900 ರೂಪಾಯಿ", "ಡೆಲಿವರಿ 50 ರೂಪಾಯಿ", "ಡೀಲರ್‌ಗೆ 700 ರೂಪಾಯಿ", "ಒಟ್ಟು 1700 ರೂಪಾಯಿ", "ಎರಡೂ 1700 ರೂಪಾಯಿ", "ಸೇಲ್ 700 ರೂಪಾಯಿ", "ಆನ್‌ಲೈನ್ 750 ರೂಪಾಯಿ", "ತುಂಬಾ ಒಳ್ಳೆಯ ಕ್ವಾಲಿಟಿ 900 ರೂಪಾಯಿ",
  ])("a remark is never a product: %s", (remark) => {
    const said = `Dal 90 rupees. Shirt 800 rupees, ${remark}. Sugar 45 rupees`;
    const got = read(said) ?? [];
    expect(got.filter((x) => !["Dal", "Shirt", "Sugar"].includes(x[0])), said).toEqual([]);
    expect(got).toContainEqual(["Dal", "90"]);
    expect(got).toContainEqual(["Sugar", "45"]);
    seen(said);
  });
  it.each(["buying price 600 rupees", "bought for 600 rupees", "profit 200 rupees", "margin 200 rupees", "cost price 600 rupees", "my cost 600 rupees", "కొన్నది 600 రూపాయలు", "కొనుగోలు ధర 600 రూపాయలు", "లాభం 200 రూపాయలు", "खरीद 600 रुपये", "ख़रीदा 600 रुपये", "मुनाफा 200 रुपये", "लागत 600 रुपये", "ಖರೀದಿ 600 ರೂಪಾಯಿ", "ಕೊಂಡದ್ದು 600 ರೂಪಾಯಿ", "ಲಾಭ 200 ರೂಪಾಯಿ", "kharid 600 rupees"])("what the shop paid or earns stops the whole reading: %s", (remark) => {
    for (const said of [`Saree 800 rupees, ${remark}, dhoti 300 rupees`, `${remark}, saree 800 rupees, dhoti 300 rupees`]) {
      expect(read(said), said).toEqual([]);
      seen(said);
    }
  });
  // the second review of 24 Dec 2026: what the shop pays, or used to take, is never saved, in a list and alone
  it.each([
    "Shirt costs me 300 rupees", "Shirt costs us 300 rupees", "Shirt cost to me 300 rupees", "Shirt costed 300 rupees", "Shirt costing 300 rupees", "Shirt we get it for 300 rupees", "Shirt brought for 300 rupees", "Shirt company price 300 rupees", "Shirt company rate 300 rupees",
    "Shirt supplier 300 rupees", "Shirt factory 300 rupees", "Shirt actual cost 300 rupees", "Shirt by price 300 rupees", "Shirt baying price 300 rupees", "Shirt prophet 300 rupees", "Shirt konnadhi 300 rupees", "Shirt labam 300 rupees", "Shirt techindi 300 rupees", "Shirt techchindi 300 rupees",
    "Shirt naaku padindi 300 rupees", "Shirt maaku 300 rupees", "Shirt humko 300 rupees", "Shirt mujhe 300 rupees", "Shirt namage 300 rupees", "Shirt liya 300 rupees", "Shirt aati hai 300 rupees", "Shirt market rate 300 rupees", "Shirt old rate 300 rupees", "Shirt patha rate 300 rupees", "Shirt pehle 300 rupees", "Shirt, for us, 300 rupees",
    "చొక్కా ధర మాకు 300 రూపాయలు", "చొక్కా నాకు 300 రూపాయలు", "చొక్కా తెచ్చింది 300 రూపాయలు", "చొక్కా కంపెనీ ధర 300 రూపాయలు", "చొక్కా పాత ధర 300 రూపాయలు", "చొక్కా మాకు 300 రూపాయలకు వస్తుంది",
    "कमीज का दाम हमें 300 रुपये", "कमीज मुझे 300 रुपये", "कमीज हमको 300 रुपये", "कमीज आती है 300 रुपये", "कमीज लाया 300 रुपये", "कमीज असल दाम 300 रुपये", "कमीज कंपनी रेट 300 रुपये", "कमीज पहले 300 रुपये", "कमीज पुराना रेट 300 रुपये", "कमीज 300 रुपये में पड़ती है",
    "ಅಂಗಿ ಬೆಲೆ ನಮಗೆ 300 ರೂಪಾಯಿ", "ಅಂಗಿ ನನಗೆ 300 ರೂಪಾಯಿ", "ಅಂಗಿ ತಂದಿದ್ದು 300 ರೂಪಾಯಿ", "ಅಂಗಿ ಅಸಲಿ 300 ರೂಪಾಯಿ", "ಅಂಗಿ ಹಳೆ ಬೆಲೆ 300 ರೂಪಾಯಿ", "ಅಂಗಿ ಮೊದಲು 300 ರೂಪಾಯಿ",
  ])("never a price: %s", (said) => {
    expect(readSaid("products", said).form.price, said).toBe("");
    for (const text of [`${said}, dal 800 rupees`, `Dal 800 rupees. ${said}`, `Dal 800 rupees, ${said}, sugar 45 rupees`]) {
      expect((read(text) ?? []).filter((x) => x[1] === "300"), text).toEqual([]);
      if (severalIn("products", text)) seen(text);
    }
  });
  it.each([
    "Shirt old rate 400 rupees, new rate 500 rupees", "Shirt patha rate 400 kotha rate 500", "Shirt pehle 700 rupees ab 500 rupees", "చొక్కా తెచ్చింది 300 రూపాయలు అమ్మేది 500 రూపాయలు", "कमीज आती है 300 रुपये बिकती है 500 रुपये", "ಅಂಗಿ ತಂದಿದ್ದು 300 ರೂಪಾಯಿ ಮಾರೋದು 500 ರೂಪಾಯಿ",
  ])("two prices, one of them old or the shop's own: neither is taken: %s", (said) => {
    expect(readSaid("products", said).form.price).toBe("");
    for (const text of [said, `Dal 90 rupees. ${said}`]) expect((read(text) ?? []).filter((x) => x[0] !== "Dal"), text).toEqual([]);
  });
  it.each(["wastage 200 rupees", "making 200 rupees", "making charges 200 rupees", "labour 200 rupees", "commission 200 rupees", "credit 200 rupees", "udhar 200 rupees", "తరుగు 200 రూపాయలు", "మజూరీ 200 రూపాయలు", "मजदूरी 200 रुपये", "उधार 200 रुपये", "ಮಜೂರಿ 200 ರೂಪಾಯಿ", "ಕೂಲಿ 200 ರೂಪಾಯಿ"])("money that is no product: %s", (remark) => {
    const said = `Dal 90 rupees. Ring 5000 rupees, ${remark}. Sugar 45 rupees`;
    expect((read(said) ?? []).filter((x) => !["Dal", "Sugar"].includes(x[0])), said).toEqual([]);
    seen(said);
  });
  it("MRP in every script is a word of the price, never part of the name", () => {
    for (const [said, name] of [["Soap MRP 50", "Soap"], ["సబ్బు ఎంఆర్‌పి 50", "సబ్బు"], ["साबुन एमआरपी 50", "साबुन"], ["ಸೋಪು ಎಂಆರ್‌ಪಿ 50", "ಸೋಪು"]]) expect(readSaid("products", said).form, said).toMatchObject({ name, price: "50" });
  });
  it("said in everyday words", () => {
    expect(read("Rice 60 rupayi, dal 90 rupayi")).toEqual([["Rice", "60"], ["dal", "90"]]);
    expect(read("साड़ी 900 रुपये की है, धोती 300 रुपये का है")).toEqual([["साड़ी", "900"], ["धोती", "300"]]);
    expect(manyIn("ಸೀರೆ 900 ರೂಪಾಯಿ 3 ಇದೆ. ಪಂಚೆ 300 ರೂಪಾಯಿ")?.items.map((x) => [x.form.name, x.form.price, x.form.count])).toEqual([["ಸೀರೆ", "900", "3"], ["ಪಂಚೆ", "300", ""]]);
    for (const said of ["साबुन 100 रुपये 3 पीस। धोती 300 रुपये", "साबुन 100 रुपये, 3 पीस। धोती 300 रुपये"]) expect(read(said)).toEqual([["धोती", "300"]]); // (100 for all three, or for one? left out)
  });
  it("words that only look like it are no reason to leave a product out", () => {
    expect(read("Dal 90 rupees, call me. Rice 60 rupees")).toEqual([["Dal", "90"], ["Rice", "60"]]);
    expect(read("Old rice 60 rupees, tandoori roti 20 rupees")).toEqual([["Old rice", "60"], ["tandoori roti", "20"]]);
    expect(readSaid("products", "ತಂದೂರಿ ರೊಟ್ಟಿ 20 ರೂಪಾಯಿ").form.price).toBe("20");
    expect(readSaid("products", "Aata 60 rupees").form.price).toBe("60");
  });
  it("a colour before the item is unclear for every item: left out and named", () => {
    for (const [said, colours] of [["Red, cotton saree 800 rupees, green, silk saree 4500 rupees", ["Red", "green"]], ["लाल, साड़ी 800 रुपये, हरा, धोती 300 रुपये", ["लाल", "हरा"]], ["ఎరుపు, చీర 800 రూపాయలు, ఆకుపచ్చ, పంచె 300 రూపాయలు", ["ఎరుపు", "ఆకుపచ్చ"]], ["ಕೆಂಪು, ಸೀರೆ 800 ರೂಪಾಯಿ, ಹಸಿರು, ಪಂಚೆ 300 ರೂಪಾಯಿ", ["ಕೆಂಪು", "ಹಸಿರು"]]] as const) {
      const r = manyIn(said);
      expect(r?.items.map((x) => [x.form.colours, x.left]), said).toEqual([[[], ""], [[], ""]]);
      expect(r?.left, said).toEqual(colours);
    }
    expect(manyIn("Saree 800 rupees, green, dhoti 300 rupees")?.left).toEqual(["green"]);
    expect(manyIn("Saree 800 rupees, green, dhoti 300 rupees, blue")?.items.map((x) => x.form.colours)).toEqual([["green"], ["blue"]]);
    expect(manyIn("Saree 800 rupees. Green, dhoti 300 rupees")?.items[0].form.colours).toEqual([]);
  });
  it("words with letters that are in no product always come back", () => {
    for (const [said, left] of [["Rice 60 rupees, dal ninety, sugar 45 rupees", ["dal ninety"]], ["Rice 60 rupees, belt, sugar 45 rupees", ["belt"]]] as const) expect([manyIn(said)?.left, manyIn(said)?.again]).toEqual([left, left]);
  });
  it("the longest text the box takes is read quickly", () => {
    const started = performance.now();
    for (const bit of ["a ", "1 ", "and ", "a 1 rupees ", "a 1 rupees, ", ". ", ",", "saree and "]) manyIn(`Saree 5 rupees, dal 6 rupees, ${bit.repeat(600)}`.slice(0, 600));
    expect(performance.now() - started).toBeLessThan(3000);
  });
});
