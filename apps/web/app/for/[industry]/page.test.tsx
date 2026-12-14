import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ notFound: () => { throw new Error("NEXT_NOT_FOUND"); } }));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }), headers: async () => new Headers() }));

import { IndustryPage } from "@/components/v2/site/v9/IndustryPage";
import { siteT } from "@/i18n/site";
import { industryBySlug, INDUSTRY_PAGES } from "@/lib/site/industries";
import { industryIn } from "@/lib/site/industry-words";

import IndustryRoute from "./page";

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

describe("/for/<industry>", () => {
  it("is a 404 unless INDUSTRY_PAGES=1", async () => {
    await expect(IndustryRoute({ params: Promise.resolve({ industry: "clinics" }) })).rejects.toThrow("NEXT_NOT_FOUND");
  });
  it("is a 404 for an industry we do not have, even with the flag on", async () => {
    vi.stubEnv("INDUSTRY_PAGES", "1");
    await expect(IndustryRoute({ params: Promise.resolve({ industry: "nothing" }) })).rejects.toThrow("NEXT_NOT_FOUND");
  });
  it("says in the hero that phone calls and automatic WhatsApp are switched on with you in early access", () => {
    const { container } = render(<IndustryPage industry={industryBySlug("coaching")!} t={siteT("en")} />);
    expect(container.querySelector("#hero [data-part='setup-notice']")?.textContent).toContain("Phone calls and automatic WhatsApp are not on by themselves yet: we switch them on with you in early access.");
  });
  it("one h1, three sections, the example call said to be made up, the pricing line and ONE call to action in the hero", () => {
    const { container } = render(<IndustryPage industry={industryBySlug("wholesale")!} t={siteT("en")} />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(container.querySelectorAll("[data-part='industry-sections'] > li")).toHaveLength(3);
    expect(container.querySelector("[data-part='sample-call']")?.textContent).toContain("Made up for this page");
    expect(container.querySelectorAll("[data-part='sample-call'] li")).toHaveLength(4);
    expect(container.querySelector("[data-part='pricing-line']")?.textContent).toContain("₹499 a month for your business number");
    expect(container.querySelectorAll("[data-part='hero-cta']")).toHaveLength(1);
    expect(container.querySelector("a[href='/#how']")).not.toBeNull(); // the header's in-page links go to the home page
  });
  it("speaks Telugu, Hindi and Kannada: headline, sections, the example call, the price line and the picker to the same page in each language", () => {
    for (const [lang, script] of [["te", /[\u0C00-\u0C7F]/], ["hi", /[\u0900-\u097F]/], ["kn", /[\u0C80-\u0CFF]/]] as const) {
      for (const spec of INDUSTRY_PAGES) {
        const { industry, ui } = industryIn(spec.slug, lang)!;
        for (const text of [industry.label, industry.headline, industry.sub, industry.metaTitle, industry.metaDescription, ...industry.call, ...industry.sections.flatMap((x) => [x.title, x.text]), ...Object.values(ui)]) expect(text, `${lang} ${spec.slug}`).toMatch(script);
        expect(industry.sections, `${lang} ${spec.slug}`).toHaveLength(3);
        expect(industry.call, `${lang} ${spec.slug}`).toHaveLength(4);
        // the same honest words as the English: "opening soon" in the title, "being set up" in the description, and no price or number that is not the plans'
        expect(industry.metaDescription, `${lang} ${spec.slug}`).toMatch(/సెటప్|सेटअप|ಸೆಟಪ್/);
        expect(`${industry.sub} ${industry.metaDescription} ${industry.headline}`.replace(/Stack19/g, ""), `${lang} ${spec.slug}`).not.toMatch(/₹|\d/);
      }
      const { industry, ui } = industryIn("clinics", lang)!;
      const { container } = render(<IndustryPage industry={industry} ui={ui} lang={lang} t={siteT(lang)} />);
      expect(container.querySelector("h1")?.textContent).toBe(industry.headline);
      expect(container.querySelector("[data-part='pricing-line']")?.textContent).toContain(lang === "kn" ? "ಜಿಎಸ್‌ಟಿ" : "GST"); // Kannada in Kannada letters (owner, 14 Dec 2026)
      expect(container.querySelector("[data-part='pricing-line']")?.textContent).toContain("₹499");
      expect(container.querySelector(`a[href='/${lang}#how']`)).not.toBeNull();
      const options = [...container.querySelectorAll("select option")].map((o) => o.getAttribute("value"));
      expect(options).toEqual(["en", "te", "hi", "kn"]);
      cleanup();
    }
  });
});
