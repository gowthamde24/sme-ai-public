import fs from "node:fs";
import path from "node:path";
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/design/fonts", () => ({ v2FontClassName: () => "font-vars", teluguFontVariable: "te-font", teluguDemoFontVariable: "te-demo-font" }));
class NotFound extends Error {}
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new NotFound("404");
  },
  permanentRedirect: (to: string) => {
    throw new Error(`REDIRECT ${to}`);
  },
  redirect: (to: string) => {
    throw new Error(`REDIRECT ${to}`);
  },
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
  usePathname: () => "/",
}));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }), headers: async () => new Headers() }));
vi.mock("@/i18n/get-lang", () => ({ getSiteLang: async () => "en", getLang: async () => "en" }));

import { SiteRoute } from "@/app/site-route";
import { siteT } from "@/i18n/site";
import { SITE_LANGS } from "@/i18n/site-lang";
import { isClosedPath, isServed } from "@/lib/site/mode";
import { resolveSite } from "@/lib/site/routes";

import { HomeFooter } from "./home2/HomeFooter";
import { SiteFooter } from "./SiteFooter";

/**
 * Every link of the site's footers opens a page on stack19.com (the PUBLIC site: SITE_MODE=website, no draft pages). Found 30 Nov 2026: /acceptable-use answered 404 there, because an address with a route
 * file of its own is served by THAT file, and the file said "not found" off staging while the public site's page of the same name was never reached. So a link is checked against the route that serves it.
 */
const APP = path.resolve(__dirname, "../../../app");
const ROUTE_FILE = (p: string) => ["", "(legal)"].map((group) => path.join(APP, group, p, "page.tsx")).find((f) => fs.existsSync(f)) ?? null;

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

async function opens(href: string): Promise<true | string> {
  const clean = href.split(/[?#]/)[0];
  if (isClosedPath(clean)) return true; // the app's own addresses: in website mode proxy.ts answers them with the "Opening soon" page
  const own = clean === "/" ? null : ROUTE_FILE(clean.slice(1));
  try {
    if (own) {
      const mod = (await import(/* @vite-ignore */ own)) as { default: (props: unknown) => unknown };
      const out = (await mod.default({ params: Promise.resolve({}), searchParams: Promise.resolve({}) })) as { type?: unknown; props?: { segments: string[] } };
      if (out?.type === SiteRoute) await SiteRoute(out.props as { segments: string[] });
      return true;
    }
    const hit = resolveSite(clean.split("/").filter(Boolean));
    return clean === "/" || (hit !== null && isServed(hit.target)) ? true : "no page of the public site has this address";
  } catch (error) {
    if (error instanceof Error && error.message.startsWith("REDIRECT ")) return opens(error.message.slice("REDIRECT ".length));
    return error instanceof NotFound ? "its route answers 404" : `its route failed: ${(error as Error).message.slice(0, 120)}`;
  }
}

describe("the public site's footers", () => {
  it.each(SITE_LANGS)("every link opens on stack19.com (%s)", async (lang) => {
    vi.stubEnv("SITE_MODE", "website");
    vi.stubEnv("LEGAL_DRAFT_PAGES", "");
    const hrefs = new Set<string>();
    for (const footer of [<SiteFooter key="a" t={siteT(lang)} lang={lang} target={{ kind: "page", page: "help" }} />, <HomeFooter key="b" t={siteT(lang)} lang={lang} />]) {
      const { container } = render(footer);
      for (const a of container.querySelectorAll("a[href]")) {
        const href = a.getAttribute("href") ?? "";
        if (href.startsWith("/")) hrefs.add(href);
      }
      cleanup();
    }
    expect(hrefs.size).toBeGreaterThan(8);
    const dead: string[] = [];
    for (const href of hrefs) {
      const ok = await opens(href);
      if (ok !== true) dead.push(`${href}: ${ok}`);
    }
    expect(dead).toEqual([]);
  });
});

describe("the two Acceptable use pages (both approved by the owner, 30 Nov 2026)", () => {
  it("the short public page links to the full policy, and both open on stack19.com", async () => {
    vi.stubEnv("SITE_MODE", "website");
    vi.stubEnv("LEGAL_DRAFT_PAGES", "");
    expect(await opens("/acceptable-use")).toBe(true);
    expect(await opens("/acceptable-use/policy")).toBe(true);
    const { SitePage } = await import("./SitePage");
    const { renderToStaticMarkup } = await import("react-dom/server");
    const out = renderToStaticMarkup(<SitePage lang="en" target={{ kind: "page", page: "acceptable-use" }} actions={{ contactChat: vi.fn(), quoteChat: vi.fn(), chatAvailable: false, waitlist: vi.fn(), talk: vi.fn() } as never} />);
    expect(out).toMatch(/<a[^>]+data-part="aup-full"[^>]*>/);
    expect(out.match(/<a[^>]+data-part="aup-full"[^>]*>/)?.[0]).toContain('href="/acceptable-use/policy"');
  });
  it("the full policy is published like the other legal pages: its version, no draft banner or draft words, no adviser named, and no {placeholder} left", async () => {
    const { LegalDoc } = await import("@/components/v2/legal/LegalDoc");
    const { LEGAL_VERSION, PAGE_REVISIONS, DRAFT_DOC_IDS } = await import("@/lib/legal/version");
    const { container } = render(<LegalDoc id="aup" lang="en" />);
    const text = container.textContent ?? "";
    expect(DRAFT_DOC_IDS).not.toContain("aup");
    expect(container.querySelector('[data-legal="draft-banner"]')).toBeNull();
    expect(text).toContain(`Version ${PAGE_REVISIONS.aup ?? LEGAL_VERSION}`); // the policy did not change on 22 Dec 2026: it keeps the number the database holds
    expect(text).toContain("5. Your duties as the business that calls");
    expect(text).not.toMatch(/draft|advocate|lawyer|\{[a-z_]+\}/i);
  });
  it("the two say the same: the calling hours, the 7 days of a written enquiry, and what happens when a rule is broken", async () => {
    const { AUP } = await import("@/lib/legal/aup-text");
    const { pubDict } = await import("@/i18n/public");
    const full = JSON.stringify(AUP);
    const short = pubDict("en");
    expect(full).toContain("between 10 am and 9 pm India time");
    expect(full).toContain("7 days");
    expect(short["pub.aup.duty.2"]).toContain("7 days");
    expect(short["pub.aup.end"]).toContain("pause your calling or close the account");
    expect(full).toMatch(/pause your calling, switch off a job, or close the account/);
    for (const rule of ["agreed", "proof", "stop", "who you are", "law"]) expect(full.toLowerCase(), rule).toContain(rule);
  });
});
