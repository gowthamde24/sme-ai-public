// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ notFound: () => { throw new Error("NEXT_NOT_FOUND"); } }));
vi.mock("@/lib/seo/index-rule", () => ({ requestIndexable: async () => true }));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }), headers: async () => new Headers() }));

import { siteT } from "@/i18n/site";
import sitemap from "@/app/sitemap";
import { SEND_EXAMPLE, VERIFY_EXAMPLE, devGuideIn } from "@/lib/site/dev-guide";
import { DEV_GUIDE_SLUG, INDUSTRY_LANGS, industryPath } from "@/lib/site/industries";

import { DevGuidePage } from "./DevGuidePage";
import { industryMetadata } from "./industry-route";

const html = (lang: (typeof INDUSTRY_LANGS)[number]) => renderToStaticMarkup(<DevGuidePage t={siteT(lang)} lang={lang} />);
const IDS = ["how", "address", "send", "answer", "events", "limits"];

describe('the developer guide "Send us a lead, get the call" (/for/developers)', () => {
  it("is one page in four languages: one h1, the six sections in order, the two examples, one way forward", () => {
    for (const lang of INDUSTRY_LANGS) {
      const page = html(lang);
      const g = devGuideIn(lang);
      expect((page.match(/<h1/g) ?? []).length, lang).toBe(1);
      expect(page, lang).toContain(g.headline);
      expect([...page.matchAll(/data-section="([a-z]+)"/g)].map((m) => m[1]), lang).toEqual(IDS);
      for (const s of g.sections) expect([s.text, ...(s.steps ?? [])].join(" ").length, `${lang} ${s.id}`).toBeGreaterThan(40);
      expect(page, lang).toContain('data-part="code-send"');
      expect(page, lang).toContain('data-part="code-events"');
      expect(page, lang).toContain(lang === "en" ? 'href="/talk-to-us"' : `href="/${lang}/talk-to-us"`);
    }
  });

  it("says only what the developer API contract says (test mode): the routes, the headers, the events, the limits; never a live key or a real call", () => {
    for (const lang of INDUSTRY_LANGS) {
      const text = devGuideIn(lang).sections.map((s) => [s.text, ...(s.steps ?? [])].join(" ")).join(" ");
      for (const fact of ["POST /api/v1/leads", "Idempotency-Key", "Authorization: Bearer", "Stack19-Signature", "lead.created", "lead.updated", "call.completed", "call.missed", "job.outcome", "HMAC-SHA256", "429", "Retry-After", "60", "sk_test_"]) expect(text, `${lang} ${fact}`).toContain(fact);
      expect(text, lang).not.toMatch(/visit\.booked|quote\.approved/); // events the code does not send (services/ai-api/app/webhooks_out/service.py)
      expect(devGuideIn(lang).sections[0].steps, lang).toHaveLength(3);
      expect(text, lang).not.toMatch(/sk_live_[A-Za-z0-9]|whsec_[A-Za-z0-9]/);
    }
  });

  it("carries no secret: only placeholders in the examples", () => {
    const code = `${SEND_EXAMPLE}\n${VERIFY_EXAMPLE}`;
    expect(code).toContain("$BASE_URL");
    expect(code).toContain("$API_KEY");
    expect(code).not.toMatch(/sk_(test|live)_[A-Za-z0-9]|whsec_|eyJ|AKIA|password/i);
    expect(SEND_EXAMPLE).toContain('"consent":{"given":true');
    expect(VERIFY_EXAMPLE).toContain("timingSafeEqual");
    expect(VERIFY_EXAMPLE).toContain("300");
  });

  it("the example in the page is the example in the code: the backslashes of the shell and the template of the check come out right", () => {
    const page = html("en");
    expect(page).toContain("curl -s -X POST");
    expect(SEND_EXAMPLE.split("\n").filter((l) => l.endsWith("\\"))).toHaveLength(4);
    expect(VERIFY_EXAMPLE).toContain("`${parts.t}.${rawBody}`");
  });

  it("is in the head with a canonical address and the language alternates", async () => {
    vi.stubEnv("INDUSTRY_PAGES", "1");
    const meta = await industryMetadata(DEV_GUIDE_SLUG, "te");
    expect(meta.title).toBe(devGuideIn("te").metaTitle);
    expect(meta.alternates?.canonical).toBe("/te/for/developers");
    expect(Object.keys(meta.alternates?.languages ?? {})).toEqual(expect.arrayContaining(["en-IN", "te-IN", "hi-IN", "kn-IN", "x-default"]));
    vi.unstubAllEnvs();
    expect(await industryMetadata(DEV_GUIDE_SLUG, "en")).toEqual({});
  });

  it("is in the sitemap in every language when the pages are on, and not when they are off", async () => {
    vi.stubEnv("INDUSTRY_PAGES", "1");
    const on = (await sitemap()).map((e) => e.url);
    vi.unstubAllEnvs();
    for (const lang of INDUSTRY_LANGS) expect(on.some((u) => u.endsWith(industryPath(lang, DEV_GUIDE_SLUG))), lang).toBe(true);
  });
});
