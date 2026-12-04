import { describe, expect, it } from "vitest";

import data from "./strings/app.json";

/**
 * A Hindi, Telugu or Kannada string must not carry a letter of ANOTHER Indian script (a Telugu letter inside a Hindi word reads as a broken word; found 5 Dec 2026 in a draft: "टెస్ట"). The one deliberate case: the Telugu address words
 * (సార్, మేడం, అండీ) that the voice-address settings show inside the other languages.
 */
const RANGES = { te: [0x0c00, 0x0c7f], hi: [0x0900, 0x097f], kn: [0x0c80, 0x0cff] } as const;
const FOREIGN = [[0x0980, 0x09ff], [0x0a00, 0x0a7f], [0x0a80, 0x0aff], [0x0b00, 0x0b7f], [0x0b80, 0x0bff], [0x0d00, 0x0d7f]] as const; // Bengali, Gurmukhi, Gujarati, Odia, Tamil, Malayalam
const DELIBERATE: Record<string, readonly string[]> = { "vc.addr.when_clear": ["hi", "kn"], "vc.addr.andi_only": ["hi", "kn"] };

const strayOf = (text: string, lang: keyof typeof RANGES): string => {
  let out = "";
  for (const ch of text) {
    const o = ch.codePointAt(0) ?? 0;
    for (const [l, [a, b]] of Object.entries(RANGES)) if (l !== lang && o >= a && o <= b) out += ch;
    for (const [a, b] of FOREIGN) if (o >= a && o <= b) out += ch;
  }
  return out;
};

describe("no letter of another Indian script inside a Hindi, Telugu or Kannada string", () => {
  it("every string of the app", () => {
    const entries = data as unknown as Record<string, Record<string, string>>;
    const bad: string[] = [];
    for (const [key, v] of Object.entries(entries))
      for (const lang of ["te", "hi", "kn"] as const) {
        if (DELIBERATE[key]?.includes(lang)) continue;
        const stray = strayOf(v[lang] ?? "", lang);
        if (stray) bad.push(`${key} (${lang}): ${stray}`);
      }
    expect(bad).toEqual([]);
  });
  it("the check itself sees a Telugu letter inside Hindi and a Telugu letter inside Kannada", () => {
    expect(strayOf("टెस्ट", "hi")).not.toBe("");
    expect(strayOf("ಟ್రಿಪ್", "kn")).not.toBe("");
    expect(strayOf("टेस्ट", "hi")).toBe("");
  });
});
