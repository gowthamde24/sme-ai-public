import { describe, expect, it } from "vitest";

import { asciiDigits } from "./digits";
import { leftOfRead, leftParts } from "./left-of-read";
import { readSaid, severalIn, understand } from "./say";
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
  ["Cement bag 420", "Cement bag", "420"], // no money word: asked as the price
  ["Cement bag 42", "Cement bag 42", ""], // below 100 it may be a size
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
  ["ಮಿಕ್ಸರ್ ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ", "ಮಿಕ್ಸರ್", "1500"],
  ["ಮಿಕ್ಸರ್ 1500 ರೂಪಾಯಿವರೆಗೆ", "ಮಿಕ್ಸರ್", ""], // up to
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
    for (const said of ["పాంట్ ఐదు వందల పైన 50 రూపాయలు", "पैंट पाँच सौ प्लस पचास रुपये", "Pant five hundred plus 50 rupees", "Pant half thousand rupees", "Pant 20 rs 850", "Pant price 5 hjar", "Pant paanch sau 50 rupees", "ధర ఐదు చాలా"]) expect(priceIn(said).price, said).toBe("");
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

/** The third review's sentences (23 Dec): the amount that is ASKED about ("₹95. Is that the price?"), "" = "Price?", "one at a time" = two products. */
const REVIEW: [string, string | number][] = [
  ["ఫ్యాన్ ముప్ఫై ఐదు రూపాయలు",35],["ఫ్యాన్ వేయి ఐదు వందల రూపాయలు",1500],["ಫ್ಯಾನ್ ತೊಂಭತ್ತು ಐದು ರೂಪಾಯಿ",95],["Fan fourty five rupees",45],["ఫ్యాన్ తొంబై రూపాయలు",90],["ఫ్యాన్ ఎనబై ఐదు రూపాయలు",85],["ఫ్యాన్ నలబై రూపాయలు",40],["ఫ్యాన్ అరవయ్ రూపాయలు",60],["ఫ్యాన్ డెబై రూపాయలు",70],["ఫ్యాన్ ఇరువై ఐదు రూపాయలు",25],["ఫ్యాన్ వందా రూపాయలు",100],["ಫ್ಯಾನ್ ಎಂಭತ್ತು ರೂಪಾಯಿ",80],["ಫ್ಯಾನ್ ಎಂಭತ್ತೈದು ರೂಪಾಯಿ",85],["ಫ್ಯಾನ್ ನಲ್ವತ್ತು ರೂಪಾಯಿ",40],["ಫ್ಯಾನ್ ಮುವತ್ತು ರೂಪಾಯಿ",30],["ಫ್ಯಾನ್ ಅರುವತ್ತು ರೂಪಾಯಿ",60],["ಫ್ಯಾನ್ ಎರಡು ಸಾವ್ರ ರೂಪಾಯಿ",2000],["पंखा पांच सो रुपये",500],["Fan ninty nine rupees",99],["Fan two hundered rupees",200],
  ["ఫ్యాన్ ఏదో ఐదు రూపాయలు",""],["Fan fourtty five rupees",""],["Fan 1.500 rupees",""],["Rice 1.250 kg 90 rupees",90],
  ["Shirt limit 500 rupees",""],["Shirt discount 500 rupees",""],["Shirt advance 500 rupees",""],["Shirt 500 rupees advance",""],["TV EMI 500 rupees",""],["Shirt save 500 rupees",""],["Shirt 500 rupees GST",""],["Shirt GST 50 rupees",""],["టీవీ అడ్వాన్స్ 500 రూపాయలు",""],["టీవీ ఈఎంఐ 500 రూపాయలు",""],["టీవీ డిస్కౌంట్ 500 రూపాయలు",""],["టీవీ 500 రూపాయల తగ్గింపు",""],["టీవీ జీఎస్టీ 500 రూపాయలు",""],["టీవీ 500 రూపాయలు ఆదా",""],["टीवी एडवांस 500 रुपये",""],["टीवी 500 रुपये की छूट",""],["टीवी किस्त 500 रुपये",""],["टीवी 500 रुपये की बचत",""],["ಟಿವಿ ಮುಂಗಡ 500 ರೂಪಾಯಿ",""],["ಟಿವಿ ಇಎಂಐ 500 ರೂಪಾಯಿ",""],["ಟಿವಿ 500 ರೂಪಾಯಿ ರಿಯಾಯಿತಿ",""],["ಟಿವಿ ಜಿಎಸ್‌ಟಿ 500 ರೂಪಾಯಿ",""],["ಟಿವಿ 500 ರೂಪಾಯಿ ಉಳಿತಾಯ",""],["షర్ట్ 500 రూపాయలలోపు",""],["షర్ట్ 500 రూపాయలనుంచి",""],["ಶರ್ಟ್ 500 ರೂಪಾಯಿವರೆಗೆ",""],["ಶರ್ಟ್ 500 ರೂಪಾಯಿಯೊಳಗೆ",""],["शर्ट 500 रुपयेतक",""],["Shirt within 500 rupees",""],
  ["Rice 60 kg, dal 120 rupees","one at a time"],["Rice 60 kg and dal 120 rupees","one at a time"],["బియ్యం 60 కేజీలు, పప్పు 120 రూపాయలు","one at a time"],["चावल 60 किलो, दाल 120 रुपये","one at a time"],["ಅಕ್ಕಿ 60 ಕೆಜಿ, ಬೇಳೆ 120 ರೂಪಾಯಿ","one at a time"],["Rice 60 rupees and dal","one at a time"],["Salt and pepper 50 rupees",50],
  ["Soap 100 rupees for 5 pieces",""],["Tea 50 rupees per 100 grams",""],["పాలు నెలకి 500 రూపాయలు",""],["పాలు రోజుకి 50 రూపాయలు",""],["Milk 500 rupees per month",""],["दूध महीने का 500 रुपये",""],["ಹಾಲು ತಿಂಗಳಿಗೆ 500 ರೂಪಾಯಿ",""],["సబ్బు 5 పీసులకు 100 రూపాయలు",""],
  ["Shirt 500 rupees, model 25",500],["Shirt 500 rupees model 25",500],["Soap 50 rupees, shampoo 60",50],["Paint 500 rupees, 1500",""],
  ["ಸಿಮೆಂಟ್ ನೂರು ರೂಪಾಯಿ",100],["ಸಿಮೆಂಟ್ ನೂರ ಐವತ್ತು ರೂಪಾಯಿ",150],["ಸಿಮೆಂಟ್ ಸಾವಿರ ರೂಪಾಯಿ",1000],["ಸಿಮೆಂಟ್ ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ",1500],["ಸಿಮೆಂಟ್ ಸಾವಿರದ ನೂರ ಐವತ್ತು ರೂಪಾಯಿ",1150],["వస్త్రం 5 గజాలు 500 రూపాయలు",500],["ಬಟ್ಟೆ 5 ಗಜ 500 ರೂಪಾಯಿ",500],["कपड़ा 5 गज 500 रुपये",500],["షర్ట్ 500 రూపాయలు స్టాక్ లేదు",500],["Shirt 500 rupees no stock",500],["शर्ट 500 रुपये स्टॉक नहीं",500],["ಶರ್ಟ್ 500 ರೂಪಾಯಿ ಸ್ಟಾಕ್ ಇಲ್ಲ",500],["Shirt 500 rupees, not 600",""],
  ["Kanjivaram silk saree, 8,500 rupees, red and green, 4 in stock.",8500],["Cement 420 rupees, home delivery",420],["Cotton towel, 250 rupees, blue, 10 in stock",250],["Bulb 1 year warranty 500 rupees",500],["బస్తా కేజీకి 50 రూపాయలు",50],["సిమెంట్ బస్తా 420 రూపాయలకు",420],["Off white shirt 500 rupees",""]
];
describe("everyday spellings, other money, times and second products", () => {
  it.each(REVIEW)("%s", (said, want) => {
    const h = priceIn(said);
    expect(severalIn("products", said) ? "one at a time" : h.price).toBe(String(want));
  });
  it("there is no stock: that is a count of 0, no correction", () => {
    for (const said of ["షర్ట్ 500 రూపాయలు స్టాక్ లేదు", "Shirt 500 rupees no stock", "Shirt 500 rupees out of stock", "शर्ट 500 रुपये स्टॉक नहीं", "ಶರ್ಟ್ 500 ರೂಪಾಯಿ ಸ್ಟಾಕ್ ಇಲ್ಲ"]) expect(understand("products", said), said).toMatchObject({ price: "500", count: "0" });
  });
});

/** With no money word (coordinator's decision, 23 Dec): from 100 up it is asked as the price and leaves the name; below that it stays in the name. */
const BARE_AMOUNTS: [string, string | number][] = [
  ["Saree 1500",1500],
  ["चीर 1500",1500],
  ["ಸೀರೆ 1500",1500],
  ["చీర 1500",1500],
  ["Shoes 999 only",999],
  ["Saree 2.5k",2500],
  ["साड़ी ढाई हजार",2500],
  ["చీర రెండు వేలు",2000],
  ["ಸೀರೆ ಸಾವಿರದ ಐನೂರು",1500],
  ["Saree 1500, red, 4 in stock",1500],
  ["Saree 1500 4 in stock",1500],
  ["Saree 1500 red",1500],
  ["Redmi 13",""],
  ["Size 40",""],
  ["Shirt size 140",""],
  ["Model 1500",""],
  ["Wall putty 20 kg 850",850],
  ["Cement bag 420, paint 850","one at a time"],
  ["Soap 50, shampoo 60","one at a time"],
  ["Soap 50 rupees, shampoo 60",50],
  ["Shirt 500 rupees, model 25",500],
  ["Shirt 500 rupees model 25, 4 in stock",500],
  ["Paint 500 to 600",""],
  ["Saree under 1500",""],
  ["Saree advance 1500",""],
  ["Paint 1200, sorry 1500",""],
  ["Saree 1500 1600",""],
  ["Call 9876543210",""],
  ["1500",""],
  ["Saree 1500, shampoo 60",1500],
  ["Rice 500 rupees 25 kg",500],
  ["Rice 500 rupees, 4 pieces in stock, model 7",500],
  ["Shirt 500 rupees, 4 in stock.",500],
  ["Saree 1500 per month",""],
  ["Screw 2.50 rupees",2.5],
  ["Screw 12.50 rupees",12.5],
  ["Samsung S24 500",500],
  ["Jio 5G phone 9999",9999],
  ["420 rupees cement bag 50 kg",420],
  ["Wall putty 20 kg, 850 rupees, 4 in stock",850],
];
describe("an amount with no money word, and what is left out", () => {
  it.each(BARE_AMOUNTS)("%s", (said, want) => expect(severalIn("products", said) ? "one at a time" : priceIn(said).price).toBe(String(want)));
  it("the amount leaves the name, a model or a size stays in it", () => {
    for (const [said, name] of [["Saree 1500", "Saree"], ["साड़ी ढाई हजार", "साड़ी"], ["ಸೀರೆ 1500", "ಸೀರೆ"], ["Shoes 999 only", "Shoes"], ["Redmi 13", "Redmi 13"], ["Size 40", "Size 40"], ["Wall putty 20 kg 850", "Wall putty 20 kg"]]) expect((understand("products", said) as { name: string }).name, said).toBe(name);
  });
  it("what is kept nowhere is named; the count, the colour and the name are not", () => {
    for (const [said, left] of [["Soap 50 rupees, shampoo 60", "shampoo 60"], ["Shirt 500 rupees, model 25", "model 25"], ["Shirt 500 rupees model 25, 4 in stock", "model 25"], ["Rice 500 rupees 25 kg", "25 kg"], ["సబ్బు 50 రూపాయలు, షాంపూ 60", "షాంపూ 60"], ["Wall putty 20 kg, 850 rupees, 4 in stock", ""], ["Towel 250 rupees, blue", ""], ["420 rupees cement bag 50 kg", ""]]) expect(readSaid("products", said).left, said).toBe(left);
  });
  it("also without a number, when no price is sure, and in the other styles", () => {
    for (const [said, left] of [["Soap 50 rupees, shampoo", "shampoo"], ["Saree 1500 rupees, pure silk, red and green", "pure silk"], ["Red towel under 500 rupees", "under 500 rupees"], ["Paint 1200 rupees, no, 1500 not 1200", "1200 rupees, no, 1500 not 1200"], ["సబ్బు 50 రూపాయలు, షాంపూ", "షాంపూ"], ["साबुन 50 रुपये, शैंपू", "शैंपू"], ["ಸೋಪು 50 ರೂಪಾಯಿ, ಶಾಂಪೂ", "ಶಾಂಪೂ"], ["Kanjivaram silk saree, 8,500 rupees, red and green, 4 in stock.", ""], ["Shirt 500 rupees out of stock", ""], ["Shoes 999 only", ""]]) expect(readSaid("products", said).left, said).toBe(left);
    for (const [style, said, left] of [["services", "Haircut, 30 minutes, 200 rupees, book any day.", ""], ["services", "Haircut 150 rupees, beard trim 100", "beard trim 100"], ["services", "Massage from 500 rupees, 1 hour, at home, not on Sundays", ""], ["courses", "NEET crash course, Mon to Fri 6 pm, 24,000 rupees, 30 seats.", ""], ["properties", "2 BHK flat in Kukatpally, 1,150 sq ft, 68 lakh, available.", ""], ["properties", "2 BHK flat in Kukatpally, 1,150 sq ft, 68 lakh, corner plot", "corner plot"], ["pricelist", "Cotton shirting 40s, minimum 50 metres, 118 rupees.", ""]] as const) expect(readSaid(style, said).left, said).toBe(left);
  });
  it("a number taken as the price without a money word keeps the name it came from", () => {
    expect(readSaid("products", "Honda Activa 125")).toMatchObject({ form: { name: "Honda Activa", price: "125" }, fullName: "Honda Activa 125" });
    expect(readSaid("products", "Honda Activa 125 rupees").fullName).toBeNull();
  });
  it("what the assistant's reading left out: a part whose number and words are in no draft", () => {
    const cut = { style: "services" as const, id: "a", name: "Haircut", minutes: 60, pricePaise: 250_000, priceFrom: false, booking: "any_day" as const, place: null };
    for (const [said, left] of [["Haircut 2.5k 1 hour, beard trim 100", "beard trim 100"], ["Haircut 2500 rupees and beard trim 100", "beard trim 100"], ["హెయిర్ కట్ 2500, గడ్డం 100", "గడ్డం 100"], ["Haircut 2,500, 60 minutes", ""], ["Haircut 2500, any day", ""]]) expect(leftOfRead(said, [cut]), said).toBe(left);
    // each line is a part of its own, and what the reading names always counts, even beside an item of the same name
    expect(leftOfRead("Haircut 2500\nBeard trim 100\nShave 80", [cut])).toBe("Beard trim 100, Shave 80");
    expect(leftOfRead("Haircut 2500\nHaircut 300 to 400\nShave 80", [cut], ["Haircut 300 to 400"])).toBe("Haircut 300 to 400, Shave 80");
    expect(leftOfRead("Haircut 2500\nFacial,gold 300 to 400", [cut], ["Facial, gold 300 to 400"])).toBe("Facial, gold 300 to 400"); // named once
    expect(leftOfRead("1. Haircut 2500\n2. Shave 80", [cut])).toBe("Shave 80"); // the number of the line is not a part
    expect(leftOfRead("Haircut 2500\nसाड़ी 300 से 400".normalize("NFD"), [cut], ["साड़ी 300 से 400".normalize("NFC")])).toBe("साड़ी 300 से 400".normalize("NFC"));
    const home = (name: string, pricePaise: number) => ({ ...cut, name, pricePaise });
    const homes = [home("2 BHK flat", 450_000_000), home("3 BHK villa", 900_000_000), home("3 BHK house", 600_000_000)];
    const list = "1. 2 BHK flat 45 lakh\n2. 3 BHK villa 90 lakh\n3. 3 BHK house 60 lakh";
    expect(leftParts(list, homes)).toEqual([]);
    expect(leftParts(`${list}\n4. 2 BHK flat 40 to 50 lakh`, homes, ["2 BHK flat 40 to 50 lakh"])).toEqual(["2 BHK flat 40 to 50 lakh"]);
    expect(leftParts("1. 5 kg 45 lakh", [], ["1. 5 kg 45 lakh"])).toEqual(["1. 5 kg 45 lakh"]); // a part the reading named with its number: once
    expect(leftParts("Haircut 2500, 700", [cut])).toEqual([]); // no letters, no part
  });
});
