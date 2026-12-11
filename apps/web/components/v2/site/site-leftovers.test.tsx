import { existsSync, readFileSync } from "node:fs";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/design/fonts", () => ({ v2FontClassName: () => "font-vars", teluguFontVariable: "te-font", teluguDemoFontVariable: "te-demo-font" }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/" }));
vi.mock("./v9/lazy", async () => { const m = await import("./v9/below"); return { JobsClient: m.JobsClient, FaqClient: m.FaqClient, HowDemoClient: m.HowDemoClient, TryItClient: m.TryItClient, Reveal: m.Reveal, StickyBarLazy: (await import("./v9/sticky")).StickyBar, OrbRingLazy: () => null, CallCardLazy: (await import("./v9/call-card")).CallCard, BizPickerLazy: (await import("./v9/biz-picker")).BizPicker }; });

import { renderToStaticMarkup } from "react-dom/server";

import { SITE_LANGS_SHOWN } from "@/i18n/site-lang";
import { SITE_PACKS, say } from "@/lib/site/packs";
import { PLAN_FACTS } from "@/lib/site/plans";

import { OpeningSoon } from "./OpeningSoon";
import { SitePage, type SiteActions } from "./SitePage";

const actions: SiteActions = { contactChat: vi.fn(), quoteChat: vi.fn(), chatAvailable: true };
const page = (html: string) => new DOMParser().parseFromString(html, "text/html");

beforeEach(() => vi.stubEnv("SITE_MODE", "website"));
afterEach(() => vi.unstubAllEnvs());

describe("public site leftovers (website audit, 7 Dec 2026)", () => {
  it.each([["en", "/contact"], ["te", "/te/contact"]] as const)("Opening soon (%s) has a way to reach us when no form is on", (lang, href) => {
    const doc = page(renderToStaticMarkup(<OpeningSoon lang={lang} />));
    expect(doc.querySelector(`main#main [data-part="opening-soon"] a[href="${href}"]`)).not.toBeNull(); // and the skip link has somewhere to go
  });

  it("/acceptable-use is not inside the legal frame (it has the site's own header, main and footer)", () => {
    expect(existsSync("app/(legal)/acceptable-use/page.tsx")).toBe(false);
    expect(existsSync("app/acceptable-use/page.tsx")).toBe(true);
    const doc = page(renderToStaticMarkup(<SitePage lang="en" target={{ kind: "page", page: "acceptable-use" }} actions={actions} />));
    expect(doc.querySelectorAll("main")).toHaveLength(1);
  });

  it("the legal pages offer the same languages as the rest of the site", () => {
    expect(readFileSync("components/v2/legal/LegalFrame.tsx", "utf8")).toContain("langs={shownLangs(lang)}");
  });

  it("the pricing page that is drawn carries the plans for search engines", () => {
    const doc = page(renderToStaticMarkup(<SitePage lang="en" target={{ kind: "page", page: "pricing" }} actions={actions} />));
    const data = [...doc.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent ?? "{}") as { "@type": string; offers?: { price: number }[] });
    expect(data.find((d) => d["@type"] === "SoftwareApplication")?.offers?.map((o) => o.price)).toEqual([PLAN_FACTS.extraNumber]); // one plan, Pay per use: its monthly price is the phone number (11 Dec 2026)
    expect(data.some((d) => d["@type"] === "FAQPage")).toBe(true);
  });

  it("the home page never skips a heading level", () => {
    const doc = page(renderToStaticMarkup(<SitePage lang="en" target={{ kind: "home" }} actions={actions} />));
    const levels = [...doc.querySelectorAll("h1,h2,h3,h4,h5,h6")].map((h) => [Number(h.tagName[1]), h.textContent] as const);
    expect(levels[0][0]).toBe(1);
    expect(levels.filter(([level], i) => i > 0 && level > levels[i - 1][0] + 1)).toEqual([]);
  });

  it("on the business pages a sentence that begins with the assistant begins with a capital, and no sentence is left in two languages", () => {
    const texts: { en: string }[] = [];
    const walk = (v: unknown): void => {
      if (v && typeof v === "object") {
        if (typeof (v as { en?: unknown }).en === "string") texts.push(v as { en: string });
        else Object.values(v).forEach(walk);
      }
    };
    walk(SITE_PACKS);
    const named = texts.filter((t) => t.en.includes("{assistant}"));
    expect(named.length).toBeGreaterThan(0);
    for (const t of named) {
      expect(say(t, "en")).not.toMatch(/(^|[.!?] )your assistant/);
      for (const lang of SITE_LANGS_SHOWN) if (lang !== "en" && say(t, lang) !== say(t, "en")) expect(say(t, lang), `${lang}: ${t.en}`).not.toMatch(/your assistant/i);
    }
  });
});
