import { describe, expect, it } from "vitest";

import raw from "../../../../packages/contracts/consent_line.json";

import { CONSENT_VERSION, consentLines } from "./line";

describe("the consent line (one source with C1: packages/contracts/consent_line.json)", () => {
  it("fills in the business's own name in every language the file has, and carries the version the API stores", () => {
    expect(CONSENT_VERSION).toBe(raw.version);
    const [en] = consentLines("Lakshmi Silks");
    expect(en).toEqual({ lang: "en", text: "By submitting, you agree that Lakshmi Silks may call and message you about this enquiry, including with an AI voice assistant. You can ask it to stop at any time." });
    expect(consentLines("Lakshmi Silks").map((l) => l.lang)).toEqual(["en", "te", "hi", "kn"]);
    for (const l of consentLines("Lakshmi Silks")) expect(l.text, l.lang).not.toContain("{business}");
  });
  it("never a blank name in the sentence", () => {
    expect(consentLines("  ")[0].text).toContain("agree that us may call");
  });
});
