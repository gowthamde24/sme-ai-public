// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

import { HowYouPay } from "./HowYouPay";

const words = (lang: "en" | "te" | "hi" | "kn") => Object.fromEntries(Object.entries(appDict(lang) as Record<string, string>).filter(([k]) => k.startsWith("payhow.")));

describe('"How paying works" on Billing (owner, 14 Dec 2026)', () => {
  it("says it plainly: rupees only when adding credits, the number from credits each month (and that real calls need one), free credit first and never refunded", () => {
    const html = renderToStaticMarkup(<HowYouPay words={words("en")} numberFee="499" payable />);
    expect(html).toContain("You pay in rupees only when you add credits");
    expect(html).not.toMatch(/messages/i); // no WhatsApp message is taken from credits (29 Dec 2026); what automatic replies cost has its own line, shown only while the API charges
    expect(html).toContain("Your business number is ₹499 a month, taken from your credits.");
    expect(html).toContain("Real phone calls need a business number");
    expect(html).toContain("never refunded");
  });
  it("in the app's four languages, with the fee filled in", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      const html = renderToStaticMarkup(<HowYouPay words={words(lang)} numberFee="499" payable />);
      expect(html, lang).toContain("₹499");
      expect(html, lang).not.toMatch(/payhow\.|\{number\}/);
    }
  });
  it("promises nothing about paying until payments open: only the calm sentence and the free-credit line (planner, 14 Dec 2026)", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const html = renderToStaticMarkup(<HowYouPay words={words(lang)} numberFee="499" payable={false} />);
      expect(html, lang).toContain(words(lang)["payhow.soon"]);
      expect(html, lang).toContain(words(lang)["payhow.free"]);
      expect(html, lang).not.toContain(words(lang)["payhow.topup"]);
      expect(html, lang).not.toContain("₹499");
    }
  });
  it("the extra line's ₹199 a month only while extra lines are on, in four languages; off (no lineFee) or before payments open says nothing about lines", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const on = renderToStaticMarkup(<HowYouPay words={words(lang)} numberFee="499" lineFee="199" payable />);
      expect(on, lang).toContain('data-part="pay-line"');
      expect(on, lang).toContain("₹199");
      expect(on, lang).not.toMatch(/payhow\.|\{line\}/);
      expect(renderToStaticMarkup(<HowYouPay words={words(lang)} numberFee="499" payable />), lang).not.toContain("pay-line");
      expect(renderToStaticMarkup(<HowYouPay words={words(lang)} numberFee="499" lineFee={null} payable />), lang).not.toContain("₹199");
      expect(renderToStaticMarkup(<HowYouPay words={words(lang)} numberFee="499" lineFee="199" payable={false} />), lang).not.toContain("₹199");
    }
    expect(renderToStaticMarkup(<HowYouPay words={words("en")} numberFee="499" lineFee="199" payable />)).toContain("For one more call at the same time, add an extra line: ₹199 a month for each, taken from your credits.");
  });
});
