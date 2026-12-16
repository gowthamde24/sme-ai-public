import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { PACK_STYLE } from "@/lib/sell/style";

import { SAMPLE_ALIAS, sampleKeyOf } from "./sample-call";

const en = appDict("en") as Record<string, string>;
const has = (p: string) => `vc.cv.${p}.friendly` in en;

describe("which sample call 'How it talks' shows (10 Dec 2026)", () => {
  it("a type with its own sample keeps it; a close type borrows; the rest get the neutral default", () => {
    expect(sampleKeyOf("textiles", has)).toBe("textiles");
    expect(sampleKeyOf("clinic", has)).toBe("clinic");
    expect(sampleKeyOf("coaching", has)).toBe("education");
    expect(sampleKeyOf("dental", has)).toBe("clinic");
    expect(sampleKeyOf("digital_products", has)).toBe("default");
    expect(sampleKeyOf(null, has)).toBe("default");
  });
  it("every alias points at a sample that exists and at a type the app knows", () => {
    for (const [pack, target] of Object.entries(SAMPLE_ALIAS)) {
      expect(has(target), target).toBe(true);
      expect(Object.hasOwn(PACK_STYLE, pack), pack).toBe(true);
    }
  });
  it("the default sample is a call about services and prices in every language: nobody drops by, no shop", () => {
    for (const l of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(l) as Record<string, string>;
      for (const tone of ["friendly", "respectful", "quick"]) {
        const text = d[`vc.cv.default.${tone}`];
        expect(text.split("\n").length, `${l} ${tone}`).toBe(4);
        expect(text, `${l} ${tone}`).not.toMatch(/drop by|open tomorrow|shop|దుకాణ|షాప్|दुकान|ಅಂಗಡಿ/i);
      }
    }
  });
});
