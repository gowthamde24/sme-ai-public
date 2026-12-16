import { describe, expect, it } from "vitest";

import raw from "../../../../packages/contracts/consent_line.json";

import { CONSENT_VERSION, consentLines } from "./line";

describe("the consent line (one source with C1: packages/contracts/consent_line.json)", () => {
  it("fills in the business's own name in every language the file has, and carries the version the API stores", () => {
    expect(CONSENT_VERSION).toBe(raw.version);
    const [en] = consentLines("Lakshmi Silks");
    expect(en).toEqual({ lang: "en", text: "By submitting, you agree to be called and messaged by Lakshmi Silks about this enquiry." });
    for (const l of consentLines("Lakshmi Silks")) expect(l.text, l.lang).not.toContain("{business}");
  });
  it("never a blank name in the sentence", () => {
    expect(consentLines("  ")[0].text).toContain(" by us about");
  });
});
