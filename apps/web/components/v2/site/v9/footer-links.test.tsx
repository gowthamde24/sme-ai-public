import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import { INDUSTRY_PAGES } from "@/lib/site/industries";

import { V9Ftr, V9Hdr } from "./generated";

afterEach(() => { cleanup(); vi.unstubAllEnvs(); document.cookie = "sme_lang=; max-age=0"; });
const hrefs = (root: ParentNode) => [...root.querySelectorAll("a")].map((a) => a.getAttribute("href") ?? "");

describe("the home page's header and footer links go somewhere (site check, 11 Dec 2026)", () => {
  it("has no link to a part the page does not have", () => {
    vi.stubEnv("INDUSTRY_PAGES", "1");
    const t = siteT("en");
    const { container } = render(<><V9Hdr t={t} lang="en" hrefs={{}} /><V9Ftr t={t} lang="en" /></>);
    expect(hrefs(container).filter((h) => h.includes("#voices"))).toEqual([]);
    expect(hrefs(container).filter((h) => h.includes("#sample-calls"))).toEqual([]); // no approved sample here: no "Voices" link at all
  });
  it("opens each kind of business on its own page, which exists", () => {
    vi.stubEnv("INDUSTRY_PAGES", "1");
    const { container } = render(<V9Ftr t={siteT("te")} lang="te" />);
    const all = hrefs(container);
    const trades = all.filter((h) => h.startsWith("/te/for/")).map((h) => h.replace("#ind-all-h", "")); // "All businesses" opens the list on the page for every other business
    expect(trades).toHaveLength(5);
    expect(all).toContain("/te/education"); // the schools page, not the coaching one
    expect(all).toContain("/te/for/textiles");
    expect(all).toContain("/te/for/small-business#ind-all-h");
    for (const h of trades) expect(INDUSTRY_PAGES.map((p) => p.slug)).toContain(h.slice("/te/for/".length));
  });
  it("a legal page opens in the language of the page the visitor came from; an English page changes no saved choice (site audit, 22 Dec 2026)", () => {
    for (const [lang, name] of [["te", "v9.ftr.23"], ["hi", "v9.ftr.24"], ["kn", "v9.ftr.25"]] as const) {
      render(<V9Ftr t={siteT(lang)} lang={lang} />);
      const link = screen.getByRole("link", { name: siteT(lang)(name) });
      link.addEventListener("click", (e) => e.preventDefault());
      fireEvent.click(link);
      expect(document.cookie, lang).toContain(`sme_lang=${lang}`);
      cleanup();
    }
    render(<V9Ftr t={siteT("en")} lang="en" />);
    const link = screen.getByRole("link", { name: siteT("en")("v9.ftr.23") });
    expect(link).toHaveAttribute("href", "/privacy");
    link.addEventListener("click", (e) => e.preventDefault());
    fireEvent.click(link);
    expect(document.cookie).toContain("sme_lang=kn");
  });
  it("opens a language in that language and remembers the choice", () => {
    render(<V9Ftr t={siteT("en")} lang="en" />);
    const links = screen.getAllByRole("link", { name: "Telugu" });
    expect(links[0]).toHaveAttribute("href", "/te");
    fireEvent.click(links[0]);
    expect(document.cookie).toContain("sme_lang=te");
  });
});
