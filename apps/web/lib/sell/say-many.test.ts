import { describe, expect, it } from "vitest";

import { manyIn } from "./say-many";

const read = (said: string) => manyIn(said)?.items.map((x) => [x.form.name, x.form.price]);
const parts = (said: string) => { const r = manyIn(said); return r && { items: r.items.map((x) => x.form.name), left: r.left }; };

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
  it("the longest text the box takes is read quickly", () => {
    const started = performance.now();
    for (const bit of ["a ", "1 ", "and ", "a 1 rupees ", "a 1 rupees, ", ". ", ",", "saree and "]) manyIn(`Saree 5 rupees, dal 6 rupees, ${bit.repeat(600)}`.slice(0, 600));
    expect(performance.now() - started).toBeLessThan(3000);
  });
});
