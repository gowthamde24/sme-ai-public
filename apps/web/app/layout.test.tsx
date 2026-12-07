import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

const jar = new Map<string, string>();
const reqHeaders = new Map<string, string>();
vi.mock("next/headers", () => ({ headers: async () => ({ get: (name: string) => reqHeaders.get(name) ?? null }), cookies: async () => ({ get: (name: string) => (jar.has(name) ? { name, value: jar.get(name) } : undefined) }) }));

import RootLayout from "./layout";

const render = async () => renderToStaticMarkup(await RootLayout({ children: <p>page</p> } as never));

describe("the root layout", () => {
  it("puts the chosen theme on <html> and nothing when there is no choice or the cookie is not ours", async () => {
    jar.clear();
    expect(await render()).not.toContain("data-theme");
    jar.set("sme_theme", "dark");
    expect(await render()).toContain('data-theme="dark"');
    jar.set("sme_theme", "light");
    expect(await render()).toContain('data-theme="light"');
    jar.set("sme_theme", "javascript:alert(1)");
    expect(await render()).not.toContain("data-theme");
  });

  it("keeps the document language and the page", async () => {
    jar.clear();
    const html = await render();
    expect(html).toContain('lang="en"');
    expect(html).toContain("<p>page</p>");
  });

  it("sets the document language from the public page's address (Telugu, Hindi, Kannada pages were all marked English)", async () => {
    jar.clear();
    reqHeaders.set("x-sme-path", "/te/pricing");
    expect(await render()).toContain('<html lang="te"');
    reqHeaders.set("x-sme-path", "/hi");
    expect(await render()).toContain('<html lang="hi"');
    reqHeaders.set("x-sme-path", "/app/tenants/abc");
    expect(await render()).toContain('<html lang="en"');
    reqHeaders.clear();
  });

  it("the cookie bar is sticky on the public website (it never lies over the footer's links) and fixed in the app", async () => {
    jar.clear();
    vi.stubEnv("SITE_MODE", "website");
    expect(await render()).toContain("sticky bottom-0 z-[70]");
    expect(await render()).not.toContain("fixed inset-x-0 bottom-0 z-[70]");
    vi.stubEnv("SITE_MODE", "");
    expect(await render()).toContain("fixed inset-x-0 bottom-0 z-[70]");
    vi.unstubAllEnvs();
  });
});
