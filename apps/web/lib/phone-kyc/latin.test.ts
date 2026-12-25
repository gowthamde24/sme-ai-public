import { describe, expect, it } from "vitest";

import { addressProblem, businessNameProblem, cityProblem, holderProblem, latinProblem, nameProblem } from "./rules";

/** Owner, 25 Dec 2026: what people type in the verification form is in English letters (it is compared with the PAN card and the GST certificate); nothing is converted. */
describe("English letters only in the typed fields", () => {
  it("Telugu, Hindi, Kannada (letters or vowel signs) are refused as 'latin'", () => {
    for (const v of ["ఆశా రావు", "आशा राव", "ಆಶಾ ರಾವ್", "Asha రావు", "Rao Silks ಅಂಗಡಿ"]) expect(latinProblem(v)).toBe("latin");
    expect(nameProblem("ఆశా రావు")).toBe("latin");
    expect(businessNameProblem("राव सिल्क्स")).toBe("latin");
    expect(addressProblem("12 మెయిన్ రోడ్, Anantapur")).toBe("latin");
    expect(cityProblem("ధర్మవరం")).toBe("latin");
    expect(holderProblem("ಆಶಾ")).toBe("latin");
  });
  it("everything a real Indian name or address holds is fine: digits, spaces, . , - / & ( ) ' # : and accents", () => {
    expect(addressProblem("D.No. 12-3/4A, Opp. Bus Stand (Main Rd) #5, Ward: 7 & 8, O'Brien Lane")).toBeNull();
    expect(nameProblem("Asha Rao")).toBeNull();
    expect(nameProblem("Zoë D'Souza")).toBeNull();
    expect(businessNameProblem("Rao & Sons (Silks) Pvt. Ltd.")).toBeNull();
    expect(cityProblem("Ananthapuramu")).toBeNull();
    expect(holderProblem("A. ASHA RAO")).toBeNull();
  });
});

describe("review of the batch", () => {
  it("| < > { } \\ are named; the apostrophe ʼ (U+02BC) is fine", () => {
    expect(addressProblem("12 Main Road | Anantapur")).toBe("chars");
    expect(nameProblem("Asha <Rao>")).toBe("chars");
    expect(nameProblem("Asha Raoʼs")).toBeNull();
  });
});

describe("the API's own word for English letters", () => {
  it("latin from the server has the same sentence as the screen's check", async () => {
    const { reasonProblem } = await import("./rules");
    expect(reasonProblem("latin")).toBe("latin");
  });
});
