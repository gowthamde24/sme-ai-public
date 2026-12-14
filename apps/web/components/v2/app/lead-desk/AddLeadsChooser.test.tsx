// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

import { AddLeadsChooser } from "./AddLeadsChooser";

const words = (lang: "en" | "te" | "hi" | "kn") => Object.fromEntries(Object.entries(appDict(lang) as Record<string, string>).filter(([k]) => k.startsWith("li.")));
const BASE = "/app/tenants/22222222-2222-2222-2222-222222222222";

describe('"Add leads": one button, four ways (owner, 14 Dec 2026)', () => {
  it("offers add one person, paste a list, Excel or CSV, and contacts or a Google Sheet, each a link to its way", () => {
    const html = renderToStaticMarkup(<AddLeadsChooser words={words("en")} base={BASE} />);
    expect(html).toContain(`href="${BASE}/add-lead"`);
    for (const source of ["paste", "file", "vcf", "sheet"]) expect(html, source).toContain(`href="${BASE}/import?source=${source}"`);
    expect(html).toContain("How do you want to add leads?");
    expect(html).not.toMatch(/company_name|buyer_type|contact_phone|JSON/); // no field names, no code
    expect(html).not.toMatch(/<script/);
  });
  it("is in the app's four languages", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      const html = renderToStaticMarkup(<AddLeadsChooser words={words(lang)} base={BASE} />);
      expect(html, lang).not.toContain("How do you want to add leads?");
      expect(html, lang).not.toContain("li.choose.");
    }
  });
});
