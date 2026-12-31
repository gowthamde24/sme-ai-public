import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const getLang = vi.fn(async () => "en");
vi.mock("@/i18n/get-lang", () => ({ getLang: () => getLang() }));
const reqHeaders = new Map<string, string>();
vi.mock("next/headers", () => ({ headers: async () => ({ get: (n: string) => reqHeaders.get(n) ?? null }), cookies: async () => ({ get: () => undefined, getAll: () => [], set: () => undefined }) })); // (the Supabase client the page builds reads getAll after the test has finished: without it that late read was an unhandled rejection that made the whole suite exit 1)

import NotFound from "./not-found";

afterEach(() => {
  vi.unstubAllEnvs();
  reqHeaders.clear();
  getLang.mockResolvedValue("en");
});

describe("the public website's own 404 (site audit 5 Dec 2026)", () => {
  it("in website mode: says the page was not found, in the site's look, with Home and Contact (not the app's 'Back to your workspaces')", async () => {
    vi.stubEnv("SITE_MODE", "website");
    const { container } = render(await NotFound());
    expect(screen.getByRole("heading", { level: 1, name: "We could not find that page" })).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/workspace/i);
    expect(container.querySelector('[data-part="site-not-found"] a[href="/"]')).not.toBeNull();
    expect(container.querySelector('[data-part="site-not-found"] a[href="/contact"]')).not.toBeNull();
    expect(container.querySelector("main#main")).not.toBeNull(); // the skip link has somewhere to go
  });
  it("reads the language from the address: /te/anything is Telugu, with the Telugu home and contact addresses", async () => {
    vi.stubEnv("SITE_MODE", "website");
    reqHeaders.set("x-sme-path", "/te/nothing-here");
    const { container } = render(await NotFound());
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("ఆ పేజీ దొరకలేదు");
    expect(container.querySelector('[data-part="site-not-found"] a[href="/te"]')).not.toBeNull();
    expect(container.querySelector('[data-part="site-not-found"] a[href="/te/contact"]')).not.toBeNull();
  });
  it("without website mode the app's page is unchanged", async () => {
    render(await NotFound());
    expect(screen.getByRole("heading", { name: "Not found" })).toBeInTheDocument();
  });
});

describe("the 404 is part of every route: it must not carry the site shell", () => {
  it("SiteNotFound imports neither SiteShell nor the header or footer (their client parts would be in every app page's first load)", async () => {
    const { readFileSync } = await import("node:fs");
    const source = readFileSync("components/v2/site/SiteNotFound.tsx", "utf8");
    expect(source).not.toMatch(/from "@\/components\/v2\/site\/(SiteShell|SiteHeader|SiteFooter)"/);
  });
});
