import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import { INDUSTRY_PAGES } from "@/lib/site/industries";
import { SITE_PACKS } from "@/lib/site/packs";

import { BusinessLinks } from "./BusinessLinks";

const hrefs = () => [...document.querySelectorAll('[data-part="business-links"] a')].map((a) => a.getAttribute("href"));
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

describe("the footer's links to the business pages", () => {
  it("in English, with the trade pages on: every pack page and every /for page, 19 in all", () => {
    vi.stubEnv("INDUSTRY_PAGES", "1");
    render(<BusinessLinks t={siteT("en")} lang="en" />);
    expect(hrefs()).toEqual([...SITE_PACKS.map((p) => `/${p.slug}`), ...INDUSTRY_PAGES.map((i) => `/for/${i.slug}`)]);
    expect(hrefs()).toHaveLength(19);
  });
  it("in Telugu, or with the trade pages off: the translated pack pages only (the /for pages are English only)", () => {
    vi.stubEnv("INDUSTRY_PAGES", "1");
    render(<BusinessLinks t={siteT("te")} lang="te" />);
    expect(hrefs()).toEqual(SITE_PACKS.map((p) => `/te/${p.slug}`));
    cleanup();
    vi.stubEnv("INDUSTRY_PAGES", "");
    render(<BusinessLinks t={siteT("en")} lang="en" />);
    expect(hrefs()).toEqual(SITE_PACKS.map((p) => `/${p.slug}`));
  });
});
