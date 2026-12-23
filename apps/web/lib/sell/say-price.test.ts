import { describe, expect, it } from "vitest";

import { understand } from "./say";
import { asciiDigits, priceIn } from "./say-price";

/** What an owner says -> [the name, the price ("" = the sheet asks), how many]. A price that is not sure is never filled in: a wrong one is told to customers. */
type Line = [said: string, name: string, price: string, count?: string];

const EN: Line[] = [
  ["Wall putty 20 kg 850 rupees 4 in stock", "Wall putty 20 kg", "850", "4"],
  ["Wall putty 20 kg, 850 rupees, 4 in stock.", "Wall putty 20 kg", "850", "4"],
  ["Kanjivaram silk saree ₹8,500", "Kanjivaram silk saree", "8500"],
  ["Cement bag Rs. 420", "Cement bag", "420"],
  ["Wall putty 20 ₹850", "Wall putty 20", "850"],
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
  ["iPhone 15 60,000 rupees", "iPhone 15", "60000"],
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
  ["షర్ట్ 400 నుంచి 450 రూపాయలు", "షర్ట్ 400 నుంచి", ""],
  ["మిక్సీ రెండున్నర వేల రూపాయలు", "మిక్సీ రెండున్నర", ""], // "two and a half" is not known here: it asks, never 1,000
  ["మిక్సీ ఇరవైఐదు వందల రూపాయలు", "మిక్సీ ఇరవైఐదు", ""],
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
  ["शर्ट 400 से 450 रुपये", "शर्ट 400 से", ""],
  ["मिक्सी इकतालीस सौ रुपये", "मिक्सी इकतालीस", ""], // 41 hundred: not known here, so never 100
  ["मिक्सी पाँच सौ इक्यावन रुपये", "मिक्सी", ""], // 551: never 500 and never 51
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
  ["ಶರ್ಟ್ 400 ರಿಂದ 450 ರೂಪಾಯಿ", "ಶರ್ಟ್ 400 ರಿಂದ", ""],
  ["ಮಿಕ್ಸರ್ ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ", "ಮಿಕ್ಸರ್", ""], // "a thousand" and "[a count we do not know] thousand" look the same: it asks
  ["ಮಿಕ್ಸರ್ ಇಪ್ಪತ್ತಾರು ಸಾವಿರ ರೂಪಾಯಿ", "ಮಿಕ್ಸರ್ ಇಪ್ಪತ್ತಾರು", ""],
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
    for (const said of ["పాంట్ ఐదు వందల పైన 50 రూపాయలు", "पैंट पाँच सौ प्लस पचास रुपये", "Pant five hundred plus 50 rupees", "Pant half thousand rupees", "Pant 20 rs 850", "ಪ್ಯಾಂಟ್ ಒಂದೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ"]) expect(priceIn(said).price, said).toBe("");
  });
  it("a number that is part of the stock sentence is not a price, and a price is not a stock count", () => {
    expect(understand("products", "Putty in stock 850 rupees")).toMatchObject({ price: "850", count: "" });
    expect(understand("products", "Cement bag 4 in stock")).toMatchObject({ name: "Cement bag", price: "", count: "4" });
  });
});
