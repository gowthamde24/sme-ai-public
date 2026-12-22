import { describe, expect, it } from "vitest";

import nextConfig from "@/next.config";
import { buildCsp } from "./csp";
import { META_POPUP_COOP, securityHeaders } from "./headers";
import { META_POPUP_SOURCES, isMetaPopupPage } from "./meta-popup-pages";

const T = "22222222-2222-4222-8222-222222222222";
const CONNECT_PAGES = [`/app/tenants/${T}/integrations/whatsapp`, `/app/tenants/${T}/lead-sources/whatsapp`];
const OTHER_PAGES = ["/", `/app/tenants/${T}`, `/app/tenants/${T}/lead-sources`, `/app/tenants/${T}/lead-sources/facebook`, `/app/tenants/${T}/integrations/whatsapp/templates`, `/app/tenants/${T}/settings/all`, "/login"];

/** Next's own rule for next.config headers: every entry whose `source` matches the path applies, and for one key the LAST match wins. */
const toRegex = (source: string) => new RegExp(`^${source.replace(/\/:path\*$/, "(?:/.*)?").replace(/:[A-Za-z]+(?!\*)/g, "[^/]+")}/?$`);
async function headersFor(path: string): Promise<Map<string, string>> {
  const rules = await nextConfig.headers!();
  const out = new Map<string, string>();
  for (const r of rules) if (toRegex(r.source).test(path)) for (const h of r.headers) out.set(h.key, h.value);
  return out;
}

describe("Meta's Embedded Signup popup can answer back on the pages that open it, and nowhere else changes (22 Dec 2026)", () => {
  it("the one shared list matches exactly the two pages that render 'Connect with Facebook'", () => {
    for (const p of CONNECT_PAGES) expect(isMetaPopupPage(p), p).toBe(true);
    for (const p of OTHER_PAGES) expect(isMetaPopupPage(p), p).toBe(false);
    expect(META_POPUP_SOURCES).toHaveLength(CONNECT_PAGES.length);
  });

  it("COOP: same-origin-allow-popups on those pages (ONE value: the later entry overrides the site-wide one); same-origin everywhere else", async () => {
    for (const p of CONNECT_PAGES) expect((await headersFor(p)).get("Cross-Origin-Opener-Policy"), p).toBe("same-origin-allow-popups");
    for (const p of OTHER_PAGES) expect((await headersFor(p)).get("Cross-Origin-Opener-Policy"), p).toBe("same-origin");
    expect(securityHeaders(true).find((h) => h.key === "Cross-Origin-Opener-Policy")?.value).toBe("same-origin");
    expect(META_POPUP_COOP.value).toBe("same-origin-allow-popups");
    const rules = await nextConfig.headers!();
    const site = rules.findIndex((r) => r.source === "/:path*");
    for (const s of META_POPUP_SOURCES) expect(rules.findIndex((r) => r.source === s), s).toBeGreaterThan(site); // after the site-wide entry, or it would lose
  });

  it("CSP: Meta's frame and connect hosts only when the proxy says it is one of those pages", () => {
    const meta = buildCsp("n", false, null, false, null, false, true);
    const plain = buildCsp("n", false, null, false, null, false, false);
    expect(meta).toMatch(/frame-src[^;]*https:\/\/www\.facebook\.com/);
    expect(meta).toMatch(/connect-src[^;]*https:\/\/graph\.facebook\.com/);
    expect(plain).not.toMatch(/facebook/);
  });
});
