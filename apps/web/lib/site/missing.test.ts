import { readdirSync, statSync } from "node:fs";
import path from "node:path";

import { afterEach, describe, expect, it, vi } from "vitest";

import { SITE_LANGS } from "@/i18n/site-lang";

import { INDUSTRY_PAGES } from "./industries";
import { isMissingPage, NOWHERE, OWN_FIRST } from "./missing";
import { isServed } from "./mode";
import { sitePath } from "./paths";
import { allTargets } from "./routes";

const dirs = (root: string): string[] => readdirSync(root).filter((n) => statSync(path.join(root, n)).isDirectory());
afterEach(() => vi.unstubAllEnvs());

describe("which addresses the public website has no page for", () => {
  it("lets every served page through, in every language", () => {
    for (const target of allTargets().filter((t) => isServed(t, "website"))) for (const lang of SITE_LANGS) expect(isMissingPage(sitePath(lang, target)), sitePath(lang, target)).toBe(false);
  });
  it("never judges an address that has a route or a folder of its own", () => {
    const top = dirs("app").flatMap((n) => (n.startsWith("(") ? dirs(path.join("app", n)) : [n]));
    for (const name of [...top, ...dirs("public")].filter((n) => !n.startsWith("[") && !n.startsWith(".") && n !== "for")) expect(OWN_FIRST, name).toContain(name);
    for (const file of ["/", "/robots.txt", "/sitemap.xml", "/manifest.webmanifest", "/sw.js", "/widget.js", "/.well-known/security.txt", "/privacy", "/acceptable-use/policy", "/opening-soon"]) expect(isMissingPage(file), file).toBe(false);
  });
  it.each(["/nothing-here", "/te/nothing-here", "/pricing/x", "/how-it-works", "/security", "/help/no-such-article", "/for/nothing", "/te/for/nothing", "/ta/for/clinics", "/en/for/clinics", "/en/pricing"])("%s has no page", (address) => {
    expect(isMissingPage(address)).toBe(true);
  });
  it("industry pages follow their switch", () => {
    const address = `/for/${INDUSTRY_PAGES[0].slug}`;
    expect(isMissingPage(address)).toBe(true);
    vi.stubEnv("INDUSTRY_PAGES", "1");
    expect(isMissingPage(address)).toBe(false);
  });
  it("the developer reference and /docs follow their own switch, in the four languages", () => {
    const addresses = ["/developers", "/te/developers", "/hi/developers", "/kn/developers", "/docs"];
    for (const address of addresses) expect(isMissingPage(address), address).toBe(true);
    vi.stubEnv("DEVELOPER_DOCS", "1");
    for (const address of addresses) expect(isMissingPage(address), address).toBe(false);
    for (const address of ["/ta/developers", "/en/developers", "/developers/x", "/docs/x"]) expect(isMissingPage(address), address).toBe(true);
  });
  it("the developer guide follows the same switch, in the four languages", () => {
    for (const address of ["/for/developers", "/te/for/developers", "/hi/for/developers", "/kn/for/developers"]) expect(isMissingPage(address), address).toBe(true);
    vi.stubEnv("INDUSTRY_PAGES", "1");
    for (const address of ["/for/developers", "/te/for/developers", "/hi/for/developers", "/kn/for/developers"]) expect(isMissingPage(address), address).toBe(false);
    expect(isMissingPage("/ta/for/developers")).toBe(true);
  });
  it("the address it is sent to is one no catch-all takes", () => {
    expect(NOWHERE.split("/").filter(Boolean)).toHaveLength(4);
  });
});
