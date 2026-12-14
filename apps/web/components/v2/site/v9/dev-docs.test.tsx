// @vitest-environment node
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
  permanentRedirect: (to: string) => {
    throw new Error(`NEXT_REDIRECT ${to}`);
  },
}));
vi.mock("@/lib/seo/index-rule", () => ({ requestIndexable: async () => true }));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }), headers: async () => new Headers() }));

import DocsRoute from "@/app/docs/page";
import SiteSecondPage from "@/app/[first]/[second]/page";
import sitemap from "@/app/sitemap";
import { siteT } from "@/i18n/site";
import { API_PREFIX, DEV_DOCS_SECTION_IDS, DIGITS, ERRORS, FIRST_ANSWER, FIRST_REQUEST, ROUTES, VERIFY_PYTHON, devDocsIn, devDocsPath } from "@/lib/site/dev-docs";
import { INDUSTRY_LANGS } from "@/lib/site/industries";

import { DevDocsPage } from "./DevDocsPage";
import { DevGuidePage } from "./DevGuidePage";
import { DevDocsScreen, devDocsMetadata } from "./dev-docs-route";
import { V9Ftr } from "./generated";

afterEach(() => vi.unstubAllEnvs());

const html = (lang: (typeof INDUSTRY_LANGS)[number]) => renderToStaticMarkup(<DevDocsPage t={siteT(lang)} lang={lang} />);
const textOf = (lang: (typeof INDUSTRY_LANGS)[number]) => {
  const d = devDocsIn(lang);
  return [...d.sections.flatMap((s) => [s.title, s.text, ...(s.points ?? [])]), ...d.routes, ...d.errors].join(" ");
};
const REPO = join(__dirname, "../../../../../..");

describe("the public developer reference (/developers, planner work order 14 Dec 2026)", () => {
  it("is one page in four languages: one h1, the ten sections in order with their anchors, the three tables, the three examples", () => {
    for (const lang of INDUSTRY_LANGS) {
      const page = html(lang);
      const d = devDocsIn(lang);
      expect((page.match(/<h1/g) ?? []).length, lang).toBe(1);
      expect(page, lang).toContain(d.headline);
      expect([...page.matchAll(/data-section="([a-z]+)"/g)].map((m) => m[1]), lang).toEqual(DEV_DOCS_SECTION_IDS);
      for (const id of DEV_DOCS_SECTION_IDS) expect(page, `${lang} ${id}`).toContain(`href="#${id}"`);
      expect(d.routes, lang).toHaveLength(ROUTES.length);
      expect(d.errors, lang).toHaveLength(ERRORS.length);
      expect(d.digits, lang).toHaveLength(DIGITS.length);
      for (const part of ["routes", "errors", "digits", "code-first", "code-answer", "code-verify", "downloads", "guide-link", "contents"]) expect(page, `${lang} ${part}`).toContain(`data-part="${part}"`);
      expect(page, lang).toContain(lang === "en" ? 'href="/talk-to-us"' : `href="/${lang}/talk-to-us"`);
      expect(page, lang).toContain(lang === "en" ? 'href="/for/developers"' : `href="/${lang}/for/developers"`);
      expect(page, lang).toContain('href="/developer-api/openapi.json"');
      expect(page, lang).not.toMatch(/<script(?![^>]*application\/ld\+json)/); // no script of its own: only the structured data
    }
  });

  it("lists the twelve routes the code has (the generated OpenAPI file), with their scopes", () => {
    const spec = JSON.parse(readFileSync(join(REPO, "apps/web/public/developer-api/openapi.json"), "utf8")) as { paths: Record<string, Record<string, unknown>> };
    const built = Object.entries(spec.paths).flatMap(([path, ops]) => Object.keys(ops).map((m) => `${m.toUpperCase()} ${path}`)).sort();
    expect(ROUTES.map((r) => `${r.method} ${API_PREFIX}${r.path}`).sort()).toEqual(built);
    expect(html("en").replace(/<!-- -->|\s+/g, "")).toContain("POST/api/v1/leads"); // drawn with the prefix
  });

  it("says what is built and no more: the five events, the retries, the signature, test mode, live keys and webhooks off by default", () => {
    for (const lang of INDUSTRY_LANGS) {
      const text = textOf(lang);
      for (const fact of ["Authorization: Bearer", "Idempotency-Key", "consent.given", "POST /api/v1/calls", "Stack19-Mode: test", "0000", "9999", "dry_run", "lead.created", "lead.updated", "call.completed", "call.missed", "job.outcome", "test.ping", "Stack19-Signature", "HMAC-SHA256", "2xx", "Retry-After", "X-RateLimit-Limit", "429", "60", "600", "sk_test_", "sk_live_", "whsec_"])
        expect(text, `${lang} ${fact}`).toContain(fact);
      const hooks = devDocsIn(lang).sections.find((s) => s.id === "webhooks")!;
      expect([hooks.text, ...(hooks.points ?? [])].join(" "), lang).toMatch(/1\D+5\D+30\D+2\D+6/); // 1, 5, 30 minutes, 2, 6 hours
      expect(text, lang).not.toMatch(/visit\.booked|quote\.approved|12 h/); // an event the code does not send; the old sixth retry
      expect(text, lang).not.toMatch(/sk_live_[A-Za-z0-9]|whsec_[A-Za-z0-9]|sk_test_[A-Za-z0-9]/);
    }
    expect(devDocsIn("en").sections.find((s) => s.id === "webhooks")!.text).toMatch(/off by default/);
    expect(devDocsIn("en").sections.find((s) => s.id === "live")!.text).toMatch(/not open yet/);
  });

  it("carries no secret: only placeholders in the examples", () => {
    const code = `${FIRST_REQUEST}\n${FIRST_ANSWER}\n${VERIFY_PYTHON}`;
    expect(FIRST_REQUEST).toContain("$BASE_URL");
    expect(FIRST_REQUEST).toContain("$API_KEY");
    expect(FIRST_REQUEST).toContain('"consent":{"given":true');
    expect(code).not.toMatch(/sk_(test|live)_[A-Za-z0-9]|whsec_[A-Za-z0-9]|eyJ|AKIA|password/i);
    expect(VERIFY_PYTHON).toContain("compare_digest");
    expect(VERIFY_PYTHON).toContain("300");
    expect(JSON.parse(FIRST_ANSWER.replace("3f1c…", "x"))).toMatchObject({ mode: "test", duplicate: false });
  });

  it("Kannada is in Kannada letters (owner, 14 Dec 2026): only code, names of standards and the brand stay in English letters", () => {
    const CODE = /[_.\-:/<>{}$]|\d/;
    const KEEP = new Set(["Authorization", "Bearer", "POST", "JSON", "ISO", "UTC", "Stack19", "curl", "https", "code", "message", "fields", "refused", "id", "type", "t", "test", "true", "unix", "seconds", "hex", "raw", "body", "key", "me", "xx"]);
    const d = devDocsIn("kn");
    const strings = [d.label, d.headline, d.sub, d.metaTitle, d.metaDescription, d.cta, d.guideLink, d.fromGuide, d.contents, d.firstLabel, d.answerLabel, d.verifyLabel, d.anyKey, d.downloads, d.openapi, d.postman, ...Object.values(d.routeHead), ...Object.values(d.errorHead), ...Object.values(d.digitHead), textOf("kn")];
    const latin = strings.join(" ").split(/\s+/).filter((w) => /[A-Za-z]/.test(w) && !CODE.test(w)).map((w) => w.replace(/[^A-Za-z]/g, ""));
    expect(latin.filter((w) => !KEEP.has(w))).toEqual([]);
  });
});

describe("the switch DEVELOPER_DOCS", () => {
  it("off (production until the planner says): the addresses are a 404, no head, no sitemap line, no footer or guide link", async () => {
    await expect(DevDocsScreen({ lang: "en" })).rejects.toThrow("NEXT_NOT_FOUND");
    expect(() => DocsRoute()).toThrow("NEXT_NOT_FOUND");
    expect(await devDocsMetadata("en")).toEqual({});
    expect((await sitemap()).some((e) => e.url.endsWith("/developers"))).toBe(false);
    vi.stubEnv("INDUSTRY_PAGES", "1");
    expect(renderToStaticMarkup(<V9Ftr t={siteT("en")} lang="en" />)).not.toContain("footer-dev-docs");
    expect(renderToStaticMarkup(<DevGuidePage t={siteT("en")} lang="en" />)).not.toContain("guide-docs-link");
  });

  it("on: the page in each language, /docs leads to it, the head has its alternates, the sitemap, the footer and the guide link to it", async () => {
    vi.stubEnv("DEVELOPER_DOCS", "1");
    expect(() => DocsRoute()).toThrow("NEXT_REDIRECT /developers");
    const te = await SiteSecondPage({ params: Promise.resolve({ first: "te", second: "developers" }) });
    expect(te.type).toBe(DevDocsScreen);
    expect(te.props).toEqual({ lang: "te" });
    expect(renderToStaticMarkup(<DevDocsPage t={siteT("te")} lang="te" />)).toContain(devDocsIn("te").headline);
    const meta = await devDocsMetadata("kn");
    expect(meta.title).toBe(devDocsIn("kn").metaTitle);
    expect(meta.alternates?.canonical).toBe("/kn/developers");
    expect(Object.keys(meta.alternates?.languages ?? {})).toEqual(expect.arrayContaining(["en-IN", "te-IN", "hi-IN", "kn-IN", "x-default"]));
    const urls = (await sitemap()).map((e) => e.url);
    for (const lang of INDUSTRY_LANGS) expect(urls.some((u) => u.endsWith(devDocsPath(lang))), lang).toBe(true);
    for (const lang of INDUSTRY_LANGS) expect(renderToStaticMarkup(<V9Ftr t={siteT(lang)} lang={lang} />), lang).toContain(`href="${devDocsPath(lang)}"`);
    expect(renderToStaticMarkup(<V9Ftr t={siteT("ta")} lang="ta" />)).toContain('href="/developers"'); // no Tamil page: the English one
    expect(renderToStaticMarkup(<DevGuidePage t={siteT("hi")} lang="hi" />)).toContain('href="/hi/developers"');
  });
});
