import { describe, expect, it } from "vitest";

import { asciiDigits } from "./digits";
import { severalIn, understand } from "./say";
import { priceIn } from "./say-price";

/** What an owner says -> [the name, the price ("" = the sheet asks), how many]. A price that is not sure is never filled in: a wrong one is told to customers. */
type Line = [said: string, name: string, price: string, count?: string];

const EN: Line[] = [
  ["Wall putty 20 kg 850 rupees 4 in stock", "Wall putty 20 kg", "850", "4"],
  ["Wall putty 20 kg, 850 rupees, 4 in stock.", "Wall putty 20 kg", "850", "4"],
  ["Kanjivaram silk saree ₹8,500", "Kanjivaram silk saree", "8500"],
  ["Cement bag Rs. 420", "Cement bag", "420"],
  ["Wall putty 20 ₹850", "Wall putty 20", ""], // 20 of what?
  ["Wall putty 20 kg ₹850", "Wall putty 20 kg", "850"],
  ["Paint 850 rs 4 in stock", "Paint", "850", "4"],
  ["Gold ring 1,25,000 rupees", "Gold ring", "125000"],
  ["Milk 2.5 litre can 180/-", "Milk 2.5 litre can", "180"],
  ["Toffee price 12.50", "Toffee", "12.5"],
  ["Bulb costs 90 rupees", "Bulb", "90"],
  ["420 rupees cement bag", "cement bag", "420"],
  ["Mixer two thousand five hundred rupees", "Mixer", "2500"],
  ["Fan one hundred and fifty rupees", "Fan", "150"],
  ["Mixer 2 thousand 500 rupees", "Mixer", "2500"],
  ["Sofa 1.5 lakh rupees", "Sofa", "150000"],
  ["iPhone 15 60,000 rupees", "iPhone 15", ""], // a number that nothing explains: ask,
  ["Cement bag", "Cement bag", ""],
  ["Cement bag 420", "Cement bag 420", ""], // a number with no money word may be a size
  ["Shirt 400 to 450 rupees", "Shirt 400 to", ""], // a range is not a price
  ["Shirt 1 500 rupees", "Shirt 1", ""], // 500 or 1,500?
  ["Small 100 rupees large 150 rupees", "Small", ""], // two prices
];
const TE: Line[] = [
  ["సిమెంట్ బస్తా 420 రూపాయలు", "సిమెంట్ బస్తా", "420"],
  ["సిమెంట్ బస్తా ౪౨౦ రూపాయలు", "సిమెంట్ బస్తా", "420"],
  ["సిమెంట్ బస్తా రూ. 420", "సిమెంట్ బస్తా", "420"],
  ["సిమెంట్ బస్తా ధర 420", "సిమెంట్ బస్తా", "420"],
  ["సిమెంట్ బస్తా ధర 420 రూపాయలు", "సిమెంట్ బస్తా", "420"],
  ["వాల్ పుట్టీ 20 కేజీ 850 రూపాయలు 4 ఉన్నాయి", "వాల్ పుట్టీ 20 కేజీ", "850", "4"],
  ["వాల్ పుట్టీ 20 కేజీ, 850 రూపాయలు, స్టాక్ 4", "వాల్ పుట్టీ 20 కేజీ", "850", "4"],
  ["బంగారు ఉంగరం 1,25,000 రూపాయలు", "బంగారు ఉంగరం", "125000"],
  ["మిక్సీ వెయ్యి ఐదు వందల రూపాయలు", "మిక్సీ", "1500"],
  ["మిక్సీ 2 వేల 500 రూపాయలు", "మిక్సీ", "2500"],
  ["ఫ్యాన్ ఐదువందల రూపాయలు", "ఫ్యాన్", "500"],
  ["420 రూపాయలు సిమెంట్ బస్తా", "సిమెంట్ బస్తా", "420"],
  ["సిమెంట్ బస్తా", "సిమెంట్ బస్తా", ""],
  ["షర్ట్ 400 నుంచి 450 రూపాయలు", "షర్ట్ 400", ""],
  ["మిక్సీ రెండున్నర వేల రూపాయలు", "మిక్సీ", "2500"],
  ["మిక్సీ చిన్నరొందల యాభై రూపాయలు", "మిక్సీ చిన్నరొందల", ""], // a hundreds word that does not exist: never 50
  ["మిక్సీ ఇరవైఐదు వందల రూపాయలు", "మిక్సీ", "2500"],
];
const HI: Line[] = [
  ["सीमेंट की बोरी 420 रुपये", "सीमेंट की बोरी", "420"],
  ["सीमेंट की बोरी ४२० रुपए", "सीमेंट की बोरी", "420"],
  ["सीमेंट की बोरी रु. 420", "सीमेंट की बोरी", "420"],
  ["सीमेंट की बोरी की कीमत 420 रुपये", "सीमेंट की बोरी", "420"],
  ["वॉल पुट्टी 20 किलो 850 रुपये 4 स्टॉक में", "वॉल पुट्टी 20 किलो", "850", "4"],
  ["सोने की अंगूठी 1,25,000 रुपये", "सोने की अंगूठी", "125000"],
  ["मिक्सी डेढ़ हजार रुपये", "मिक्सी", "1500"],
  ["मिक्सी ढाई हज़ार रुपये", "मिक्सी", "2500"],
  ["पंखा साढ़े पाँच सौ रुपये", "पंखा", "550"],
  ["पंखा सवा दो सौ रुपये", "पंखा", "225"],
  ["मिक्सी 2 हजार 500 रुपये", "मिक्सी", "2500"],
  ["420 रुपये सीमेंट की बोरी", "सीमेंट की बोरी", "420"],
  ["सीमेंट की बोरी", "सीमेंट की बोरी", ""],
  ["शर्ट 400 से 450 रुपये", "शर्ट 400", ""],
  ["मिक्सी इकतालीस सौ रुपये", "मिक्सी", "4100"],
  ["मिक्सी पचपचास सौ रुपये", "मिक्सी पचपचास", ""], // not a number: never 100
  ["मिक्सी पाँच सौ इक्यावन रुपये", "मिक्सी", "551"],
];
const KN: Line[] = [
  ["ಸಿಮೆಂಟ್ ಚೀಲ 420 ರೂಪಾಯಿ", "ಸಿಮೆಂಟ್ ಚೀಲ", "420"],
  ["ಸಿಮೆಂಟ್ ಚೀಲ ೪೨೦ ರೂಪಾಯಿ", "ಸಿಮೆಂಟ್ ಚೀಲ", "420"],
  ["ಸಿಮೆಂಟ್ ಚೀಲ ರೂ. 420", "ಸಿಮೆಂಟ್ ಚೀಲ", "420"],
  ["ಸಿಮೆಂಟ್ ಚೀಲ ಬೆಲೆ 420", "ಸಿಮೆಂಟ್ ಚೀಲ", "420"],
  ["ವಾಲ್ ಪುಟ್ಟಿ 20 ಕೆಜಿ 850 ರೂಪಾಯಿ 4 ಇವೆ", "ವಾಲ್ ಪುಟ್ಟಿ 20 ಕೆಜಿ", "850", "4"],
  ["ವಾಲ್ ಪುಟ್ಟಿ 20 ಕೆಜಿ, 850 ರೂಪಾಯಿಗಳು, ಸ್ಟಾಕ್ 4", "ವಾಲ್ ಪುಟ್ಟಿ 20 ಕೆಜಿ", "850", "4"],
  ["ಚಿನ್ನದ ಉಂಗುರ 1,25,000 ರೂಪಾಯಿ", "ಚಿನ್ನದ ಉಂಗುರ", "125000"],
  ["ಫ್ಯಾನ್ ಐನೂರು ರೂಪಾಯಿ", "ಫ್ಯಾನ್", "500"],
  ["ಮಿಕ್ಸರ್ ಎರಡು ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ", "ಮಿಕ್ಸರ್", "2500"],
  ["ಮಿಕ್ಸರ್ 2 ಸಾವಿರ 500 ರೂಪಾಯಿ", "ಮಿಕ್ಸರ್", "2500"],
  ["420 ರೂಪಾಯಿ ಸಿಮೆಂಟ್ ಚೀಲ", "ಸಿಮೆಂಟ್ ಚೀಲ", "420"],
  ["ಸಿಮೆಂಟ್ ಚೀಲ", "ಸಿಮೆಂಟ್ ಚೀಲ", ""],
  ["ಶರ್ಟ್ 400 ರಿಂದ 450 ರೂಪಾಯಿ", "ಶರ್ಟ್ 400", ""],
  ["ಮಿಕ್ಸರ್ ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ", "ಮಿಕ್ಸರ್", ""], // "a thousand" and "[a count we do not know] thousand" look the same: it asks
  ["ಮಿಕ್ಸರ್ ಇಪ್ಪತ್ತಾರು ಸಾವಿರ ರೂಪಾಯಿ", "ಮಿಕ್ಸರ್", "26000"],
];

describe("what an owner says, in four languages: the name, the price, the count", () => {
  for (const [lang, lines] of Object.entries({ en: EN, te: TE, hi: HI, kn: KN })) {
    it.each(lines)(`${lang}: %s`, (said, name, price, count = "") => {
      const f = understand("products", said);
      expect({ name: f.name, price: f.price, count: f.count }).toEqual({ name, price, count });
    });
    it(`${lang}: at least twelve sentences, and at least two that must ask`, () => {
      expect(lines.length).toBeGreaterThanOrEqual(12);
      expect(lines.filter((l) => l[2] === "").length).toBeGreaterThanOrEqual(2);
    });
  }
  it("digits of all four scripts keep their place", () => {
    expect(asciiDigits("౦౧౯ ०१९ ೦೧೯ 019")).toBe("019 019 019 019");
  });
  it("a part of an amount is never taken for the whole", () => {
    for (const said of ["పాంట్ ఐదు వందల పైన 50 రూపాయలు", "पैंट पाँच सौ प्लस पचास रुपये", "Pant five hundred plus 50 rupees", "Pant half thousand rupees", "Pant 20 rs 850", "ಪ್ಯಾಂಟ್ ಸಾವಿರ ರೂಪಾಯಿ", "Pant price 5 hjar", "Pant paanch sau 50 rupees", "ధర ఐదు చాలా"]) expect(priceIn(said).price, said).toBe("");
  });
  it("a number that is part of the stock sentence is not a price, and a price is not a stock count", () => {
    expect(understand("products", "Putty in stock 850 rupees")).toMatchObject({ price: "850", count: "" });
    expect(understand("products", "Cement bag 4 in stock")).toMatchObject({ name: "Cement bag", price: "", count: "4" });
  });
});

/** Amounts said in words or mixed, joined and separate: each against the right amount. */
const AMOUNTS: Record<string, [string, number][]> = {
  en: [["fifty rupees", 50], ["seventy five rupees", 75], ["ninety-nine rupees", 99], ["one hundred and twenty rupees", 120], ["four hundred fifty rupees", 450], ["nine hundred ninety nine rupees", 999], ["one thousand five hundred rupees", 1500], ["fifteen hundred rupees", 1500], ["fifteen hundred fifty rupees", 1550], ["two thousand five hundred rupees", 2500], ["twelve thousand rupees", 12000], ["twenty five thousand rupees", 25000], ["ninety nine thousand nine hundred ninety nine rupees", 99999], ["price one thousand five hundred", 1500], ["5k rupees", 5000]],
  te: [["యాభై రూపాయలు", 50], ["డెబ్బై ఐదు రూపాయలు", 75], ["తొంభైతొమ్మిది రూపాయలు", 99], ["నూట ఇరవై రూపాయలు", 120], ["నూటయాభై రూపాయలు", 150], ["నాలుగొందల యాభై రూపాయలు", 450], ["నాలుగు వందల యాభై రూపాయలు", 450], ["నాలుగువందలయాభై రూపాయలు", 450], ["ఆరొందల రూపాయలు", 600], ["తొమ్మిదొందల తొంభై తొమ్మిది రూపాయలు", 999], ["పదిహేనొందల యాభై రూపాయలు", 1550], ["ధర వెయ్యి ఐదొందలు", 1500], ["ధర రెండు వేల ఐదొందలు", 2500], ["రెండువేల ఐదువందల రూపాయలు", 2500], ["పన్నెండు వేల రూపాయలు", 12000], ["ఇరవై ఐదు వేల రూపాయలు", 25000], ["తొంభై తొమ్మిది వేల తొమ్మిదొందల తొంభై తొమ్మిది రూపాయలు", 99999]],
  hi: [["पचास रुपये", 50], ["पचहत्तर रुपये", 75], ["निन्यानवे रुपये", 99], ["एक सौ बीस रुपये", 120], ["चार सौ पचास रुपये", 450], ["नौ सौ निन्यानवे रुपये", 999], ["पंद्रह सौ रुपये", 1500], ["पंद्रह सौ पचास रुपये", 1550], ["कीमत एक हज़ार पाँच सौ", 1500], ["दो हजार पांच सौ पैंतीस रुपये", 2535], ["बारह हजार रुपये", 12000], ["पच्चीस हजार रुपये", 25000], ["निन्यानवे हजार नौ सौ निन्यानवे रुपये", 99999], ["कीमत सौ", 100]],
  kn: [["ಐವತ್ತು ರೂಪಾಯಿ", 50], ["ಎಪ್ಪತ್ತೈದು ರೂಪಾಯಿ", 75], ["ತೊಂಬತ್ತೊಂಬತ್ತು ರೂಪಾಯಿ", 99], ["ಇನ್ನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 250], ["ನಾನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 450], ["ಆರ್ನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 650], ["ಏಳ್ನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 750], ["ಎಂಟ್ನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 850], ["ಒಂಭೈನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 950], ["ಒಂಬೈನೂರ ತೊಂಬತ್ತೊಂಬತ್ತು ರೂಪಾಯಿ", 999], ["ಆರು ನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 650], ["ಬೆಲೆ ಸಾವಿರದ ಐನೂರು", 1500], ["ಒಂದು ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ", 1500], ["ಎರಡು ಸಾವಿರದ ಐನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 2550], ["ಒಂದೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ", 1500], ["ಇಪ್ಪತ್ತೈದು ಸಾವಿರ ರೂಪಾಯಿ", 25000], ["ತೊಂಬತ್ತೊಂಬತ್ತು ಸಾವಿರದ ಒಂಬೈನೂರ ತೊಂಬತ್ತೊಂಬತ್ತು ರೂಪಾಯಿ", 99999]],
};
describe("amounts in words, from 50 to 99,999", () => {
  for (const [lang, lines] of Object.entries(AMOUNTS)) {
    it.each(lines)(`${lang}: %s`, (said, value) => {
      expect(priceIn(said).price).toBe(String(value));
      const name = { en: "Fan", te: "ఫ్యాన్", hi: "पंखा", kn: "ಫ್ಯಾನ್" }[lang];
      expect(understand("products", `${name} ${said}`)).toMatchObject({ name, price: String(value) });
    });
    it(`${lang}: at least ten`, () => expect(lines.length).toBeGreaterThanOrEqual(10));
  }
});

describe("not sure is never a price", () => {
  it.each([
    // a correction: which amount was meant?
    "Paint 1200 rupees, no, 1500 not 1200", "పెయింట్ 1200 రూపాయలు కాదు 1500", "पेंट 1200 रुपये नहीं 1500", "ಪೇಂಟ್ 1200 ರೂಪಾಯಿ ಅಲ್ಲ 1500", "Sorry, paint 1500 rupees", "Paint 500 rupees, I mean 600", "Paint 500 rupees nahi 600", "Paint 500 rupees kaadu 600", "Paint 500 rupees illa 600 rupees", "పెయింట్ 500 రూపాయలు లేదు 600", "ಪೇಂಟ್ 500 ರೂಪಾಯಿ ಇಲ್ಲ 600", "Paint 1200 rupees sorry 1500 rupees", "కాదు పెయింట్ 1500 రూపాయలు", "नहीं, पेंट 1500 रुपये", "ಅಲ್ಲ, ಪೇಂಟ್ 1500 ರೂಪಾಯಿ",
    // a limit
    "Shirt under 500 rupees", "Shirt from 500 rupees", "Shirt around 500 rupees", "Shirt starting 500 rupees", "Shirt not 500 rupees", "Shirt maybe 500 rupees", "Shirt 500 rupees less", "Shirt price starting from 500", "షర్ట్ 500 రూపాయల నుంచి", "షర్ట్ సుమారు 500 రూపాయలు", "शर्ट लगभग 500 रुपये", "शर्ट 500 रुपये से शुरू", "ಶರ್ಟ್ ಸುಮಾರು 500 ರೂಪಾಯಿ", "ಶರ್ಟ್ 500 ರೂಪಾಯಿಯಿಂದ",
    // a number that nothing explains
    "Paint 500 rupees 1500", "Bulb 9 90 rupees", "పెయింట్ 500 రూపాయలు ఆరొందలు", "Paint 10% 500 rupees", "షర్ట్ 1200కి 1500 రూపాయలు", "Shirt hazaar 500 rupees",
  ])("%s", (said) => expect(priceIn(said).price).toBe(""));
  it("a size, a weight, a code and the stock are explained", () => {
    for (const [said, price] of [["Bolt M8 12 rupees", "12"], ["Bulb 9 watt 90 rupees", "90"], ["Oil 1 litre 180 rupees, 12 pieces in stock", "180"], ["Shirt size 42 850 rupees", "850"], ["Shirt size 42, 850 rupees", "850"], ["Rice 25kg 1,450 rupees", "1450"], ["చక్కెర రెండు కేజీలు 90 రూపాయలు", "90"], ["తేజ లక్ష్మి చీర 900 రూపాయలు", "900"], ["ಸಕ್ಕರೆ 2 ಕೆಜಿ 90 ರೂಪಾಯಿ", "90"], ["चीनी 2 किलो 90 रुपये", "90"]]) expect(priceIn(said).price, said).toBe(price);
  });
});

describe("one product at a time", () => {
  it.each(["Soap 50 rupees, shampoo 50 rupees", "Cement bag 420, paint 850 rupees", "Small 100 rupees large 150 rupees", "సబ్బు 50 రూపాయలు, షాంపూ 60 రూపాయలు", "साबुन 50 रुपये और शैंपू 60 रुपये", "ಸೋಪು 50 ರೂಪಾಯಿ, ಶಾಂಪೂ 60 ರೂಪಾಯಿ"])("%s", (said) => expect(severalIn("products", said)).toBe(true));
  it.each(["Kanjivaram silk saree, 8,500 rupees, red and green, 4 in stock.", "Paint 1200 rupees, no, 1500 not 1200", "Shirt 400 to 450 rupees", "Wall putty 20 kg, 850 rupees, 4 in stock", "Shirt MRP 500, offer 450 rupees", "Cement bag"])("one: %s", (said) => expect(severalIn("products", said)).toBe(false));
});
