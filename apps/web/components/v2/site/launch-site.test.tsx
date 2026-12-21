// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import { hasPrelaunchMarker } from "@/lib/site/launch-words";

import { SitePage } from "./SitePage";

afterEach(() => vi.unstubAllEnvs());
const actions = { contactChat: vi.fn(), quoteChat: vi.fn(), chatAvailable: false, waitlist: vi.fn(), talk: vi.fn() } as never;
const home = (launched: boolean, lang: "en" | "te" | "kn" = "en") => renderToStaticMarkup(<SitePage lang={lang} target={{ kind: "home" }} actions={actions} launched={launched} />);

describe("the public site before and after the LAUNCH button (owner, 14 Dec 2026)", () => {
  it("before: exactly as today: early access, the waiting-list sheet, no sign-up link", () => {
    vi.stubEnv("WAITLIST", "1");
    const html = home(false);
    expect(html).toContain("Get free early access");
    expect(html).toContain('href="#early-access"');
    expect(html).not.toContain("Start free");
    expect(html).not.toMatch(/href="[^"]*\/signup"/);
  });
  it("after: Start free everywhere, every join button goes to the sign-up, no waiting-list sheet, no early-access words in the buttons", () => {
    vi.stubEnv("WAITLIST", "1");
    const html = home(true);
    expect(html).toContain("Start free");
    expect(html).not.toContain("Get free early access");
    expect(html).not.toContain('data-part="early-sheet"');
    expect(html).toMatch(/<a href="\/signup"[^>]*data-part="hero-cta"/);
    expect(html).toMatch(/<a href="\/signup"[^>]*data-part="start-free"/); // the last section's button
    expect(html).toMatch(/class="hdr-cta"/);
    expect(html).toMatch(/href="\/signup"[^>]*class="hdr-cta"|class="hdr-cta"[^>]*href="\/signup"/);
  });
  it("the pricing page (15 Dec 2026): before LAUNCH the early-access line and question; after it pay per use, GST when buying credits, and \"How do I pay?\"", () => {
    const pricing = (launched: boolean) => renderToStaticMarkup(<SitePage lang="en" target={{ kind: "page", page: "pricing" }} actions={actions} launched={launched} />);
    const before = pricing(false);
    expect(before).toContain("Early access is free");
    expect(before).toContain("What happens when free early access ends?");
    const after = pricing(true);
    expect(after).not.toMatch(/early access/i);
    expect(after).toContain("GST is added when you buy credits");
    expect(after).toContain("How do I pay?");
    expect(after).toContain("https://schema.org/InStock");
  });
  it("website mode: Start free goes to the app's own sign-up address", () => {
    vi.stubEnv("SITE_MODE", "website");
    expect(home(true)).toContain('href="https://app.stack19.com/signup"');
  });
  it("in Telugu and Kannada too (Kannada in Kannada letters)", () => {
    expect(home(true, "te")).toContain("ఫ్రీగా మొదలుపెట్టండి");
    expect(home(true, "kn")).toContain("ಫ್ರೀ ಆಗಿ ಶುರು ಮಾಡಿ");
    expect(home(false, "kn")).not.toContain("ಫ್ರೀ ಆಗಿ ಶುರು ಮಾಡಿ");
  });
  it("how it works (21 Dec 2026): before LAUNCH the early-access mark and the (soon) steps; after it neither, in the four languages", () => {
    const how = (lang: "en" | "te" | "hi" | "kn", launched: boolean) => renderToStaticMarkup(<SitePage lang={lang} target={{ kind: "page", page: "how-it-works" }} actions={actions} launched={launched} />);
    expect(how("en", false)).toMatch(/Early access/);
    expect(how("en", false)).toMatch(/\(soon\)/);
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const after = how(lang, true);
      expect(hasPrelaunchMarker(after.replace(/<[^>]+>/g, " ")), lang).toBe(false);
      expect(after, lang).not.toContain(siteT(lang)("hm.wf.early"));
    }
  });
});
