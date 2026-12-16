import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/**
 * Kannada plurals (owner, 16 Dec 2026, answer A; his 14 Dec rule): English business words take the English plural in Kannada letters, also before a Kannada ending:
 * ಕಾಲ್ಸ್, ಕಾಲ್ಸ್‌ಗೆ, ಕಾಲ್ಸ್‌ನಲ್ಲಿ, ಲೀಡ್ಸ್‌ಗೆ, ಮೆಸೇಜಸ್. "Calls" is never the Kannada plural ಕರೆಗಳು (or ಕರೆಗಳನ್ನು, ಕರೆಗಳಲ್ಲಿ…) in a screen string.
 * The singular ಕರೆ ("ಕರೆ ಮಾಡಿ") is a different word and stays. The legal texts (lib/legal) are versioned and are not checked here.
 */
const DIR = join(__dirname, "strings");
const knValues = (o: unknown, at: string, out: [string, string][]) => {
  if (Array.isArray(o)) o.forEach((x, i) => knValues(x, `${at}[${i}]`, out));
  else if (o && typeof o === "object")
    for (const [k, v] of Object.entries(o)) {
      if (k === "kn" && typeof v === "string") out.push([at, v]);
      else knValues(v, at ? `${at}.${k}` : k, out);
    }
};

describe("Kannada: 'calls' is the English plural ಕಾಲ್ಸ್, never ಕರೆಗಳು", () => {
  it("in every strings file", () => {
    const bad: string[] = [];
    for (const f of readdirSync(DIR).filter((n) => n.endsWith(".json"))) {
      const all: [string, string][] = [];
      knValues(JSON.parse(readFileSync(join(DIR, f), "utf8")), "", all);
      for (const [key, v] of all) if (v.includes("ಕರೆಗಳ")) bad.push(`${f} ${key}: ${v}`);
    }
    expect(bad).toEqual([]);
  });
});
