import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { htmlText } from "@/test/html-text";

vi.mock("@/design/fonts", () => ({ v2FontClassName: () => "font-vars", teluguFontVariable: "te-font", teluguDemoFontVariable: "te-demo-font" }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/" }));
vi.mock("./LazyIslands", async () => ({ PaverCalculator: (await import("./PaverCalculator")).PaverCalculator, ContactForm: (await import("./ContactForm")).ContactForm, WaitlistForm: (await import("./WaitlistForm")).WaitlistForm, RadarFinder: (await import("./home2/RadarFinder")).RadarFinder, LeakCalc: (await import("./home2/LeakCalc")).LeakCalc }));
// the home page's below-the-fold islands are chunks on the client; a test renders them at once
vi.mock("./v9/lazy", async () => { const m = await import("./v9/below"); return { JobsClient: m.JobsClient, FaqClient: m.FaqClient, HowDemoClient: m.HowDemoClient, TryItClient: m.TryItClient, Reveal: m.Reveal, StickyBarLazy: (await import("./v9/sticky")).StickyBar, OrbRingLazy: () => null, HeroOrbLazy: () => null, AnimGateLazy: () => null, BizPickerLazy: (await import("./v9/biz-picker")).BizPicker }; });

import { renderToStaticMarkup } from "react-dom/server";

import { type SiteLang } from "@/i18n/lang";
import { SITE_LANGS } from "@/i18n/site-lang";
import { siteDict } from "@/i18n/site";
import { isServed } from "@/lib/site/mode";
import { SITE_PACKS } from "@/lib/site/packs";
import { HELP_ARTICLES } from "@/lib/public/data";
import { sitePath, type SiteTarget } from "@/lib/site/paths";
import { allTargets } from "@/lib/site/routes";

import { OpeningSoon } from "./OpeningSoon";
import { SitePage, type SiteActions } from "./SitePage";

const actions: SiteActions = { contactChat: vi.fn(), quoteChat: vi.fn(), chatAvailable: true, waitlist: vi.fn() };
const render = (lang: SiteLang, target: SiteTarget, a: SiteActions = actions) => renderToStaticMarkup(<SitePage lang={lang} target={target} actions={a} />);
const name = (t: SiteTarget) => (t.kind === "home" ? "home" : t.kind === "page" ? t.page : t.slug);
const hrefs = (html: string) => [...html.matchAll(/href="([^"]*)"/g)].map((m) => m[1].replace(/&amp;/g, "&"));
const text = (html: string) => htmlText(html);

beforeEach(() => {
  vi.stubEnv("SITE_MODE", "website");
  vi.stubEnv("WAITLIST_API_BASE", "https://api.stack19.com"); // the form is drawn only with the production API named (lib/waitlist/api-base.ts)
});
afterEach(() => vi.unstubAllEnvs());

const served = allTargets().filter((t) => isServed(t, "website"));
const cases = served.flatMap((t) => SITE_LANGS.map((l) => [`${name(t)} ${l}`, l, t] as const));

describe("website mode: the public pages (job DQ)", () => {
  it("serves exactly the home page, the three business pages, plans, contact, the launch pages (help and its articles, status, acceptable use, refunds, Talk to us)", () => {
    expect(served.map(name)).toEqual(["home", "pricing", "contact", "help", "status", "acceptable-use", "refunds", "talk-to-us", ...HELP_ARTICLES.map((a) => a.slug), ...SITE_PACKS.map((p) => p.slug)]);
  });

  it.each(cases)("%s: no link to sign in, sign up or the app; 'Join early access' instead; no 'Start trial'; nothing unfilled", (_n, lang, target) => {
    const html = render(lang, target);
    const links = hrefs(html);
    for (const bad of ["/signup", "/login", "/app", "/setup"]) expect(links.filter((h) => h === bad || h.startsWith(`${bad}/`) || h.startsWith(`${bad}?`)), `${name(target)}: ${bad}`).toEqual([]);
    const d = siteDict(lang);
    // the home page (landing v9) says it in English until the owner reviews the new lines; the other pages have the reviewed words
    expect(text(html)).toContain(target.kind === "home" ? d["v9.hdr.9"] : d["demo.cta"]);
    expect(text(html)).not.toContain(d["nav.signin"]);
    // no "Start trial" button or link (the words of the label may appear inside other sentences: "काम शुरू करें")
    expect(html).not.toMatch(new RegExp(`>\\s*${d["nav.start"].replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*<`));
    expect(text(html)).not.toMatch(/\{(?!customer\}|business\})[a-z_]+\}/); // the home page's opening-line example shows {customer} and {business} as typed
    expect(html.match(/<h1[\s>]/g)).toHaveLength(1);
  });

  it.each(cases.filter(([, , t]) => t.kind === "pack"))("%s: the demo form is on the page (#demo) and the 'Join early access' buttons point to it", (_n, lang, target) => {
    const html = render(lang, target);
    expect(html).toContain('id="demo"');
    expect(html).toContain('data-part="waitlist"');
    expect(hrefs(html)).toContain("#demo");
    expect(text(html)).toContain(siteDict(lang)["demo.title"]);
  });

  it.each(cases)("%s: a 'Log in' link in the header and one in the footer, to the app's own sign-in (an address, not this site's closed /login) (owner, 26 Nov 2026)", (_n, lang, target) => {
    const html = render(lang, target);
    const logins = hrefs(html).filter((h) => /^https?:\/\/[^/]+\/login$/.test(h));
    expect(logins.length, "header and footer (the mobile menu draws the same link)").toBeGreaterThanOrEqual(2);
    expect([...new Set(logins)], "the app's address (SITE_APP_ORIGIN is not set), never the build's NEXT_PUBLIC_SITE_URL").toEqual(["https://app.stack19.com/login"]);
    expect(text(html)).toContain(siteDict(lang)["h2.nav.login"]);
  });

  it("the plans page has no form of its own: its buttons go to the home page's", () => {
    const html = render("te", { kind: "page", page: "pricing" });
    expect(html).not.toContain('id="demo"');
    expect(hrefs(html)).toContain("/te#early-access");
  });

  it.each(SITE_LANGS)("contact %s: ONE form, the WhatsApp one the title speaks of; early access is a link to the home page's form (site check, 11 Dec 2026)", (lang) => {
    const html = render(lang, { kind: "page", page: "contact" });
    expect(html).not.toContain('data-part="waitlist"');
    expect(html.match(/<form[\s>]/g)).toHaveLength(1);
    expect(hrefs(html)).toContain(`${sitePath(lang, { kind: "home" })}#early-access`);
    expect(text(html)).toContain(siteDict(lang)["demo.title"]);
    // the button the title promises stands above the form (site audit, 22 Dec 2026)
    const button = /<a[^>]*data-part="contact-whatsapp"[\s\S]*?<\/a>/.exec(html);
    expect(button?.[0], lang).toContain('href="https://wa.me/919502380998?text=Hi%20Stack19%2C%20I');
    expect(button?.index ?? Infinity).toBeLessThan(html.indexOf("<form"));
  });

  it("the footer lists only the pages that are served; the pages that are not are not linked from anywhere", () => {
    for (const lang of SITE_LANGS) {
      const all = cases.filter(([, l]) => l === lang).flatMap(([, , t]) => hrefs(render(lang, t)));
      for (const page of ["how-it-works", "security"] as const) expect(all.filter((h) => h.endsWith(`/${page}`)), `${lang} ${page}`).toEqual([]);
      expect(all).toContain(sitePath(lang, { kind: "page", page: "pricing" }));
      expect(all).toContain(sitePath(lang, { kind: "page", page: "contact" }));
    }
  });

  it("the home page (landing v9) has no form: its early-access buttons go to the closing card, which writes to support@ (M4, 16 Dec 2026: one address for help)", () => {
    const html = render("en", { kind: "home" });
    expect(html).not.toContain('id="demo"');
    expect(hrefs(html)).toContain("#early-access");
    expect(hrefs(html).some((h) => h.startsWith("mailto:support@"))).toBe(true);
  });

  // one test per language (the check of every page in five languages in ONE test took over the 3 s limit of the slow-test gate)
  it.each(SITE_LANGS)("making no claim we cannot prove (%s): no 'stored in India', no 'includes GST', no 'most popular', no customer logos or praise", (lang) => {
    for (const [, , t] of cases.filter(([, l]) => l === lang)) {
      const body = text(render(lang, t));
      expect(body, `${lang} ${name(t)}`).not.toMatch(/stored in India|Data stored|include[sd]? GST|incl\.? GST|most popular|testimonial|trusted by|used by|customers love/i);
    }
  });

  it("without the setting the sign-in and sign-up buttons are back", () => {
    vi.unstubAllEnvs();
    const html = render("en", { kind: "home" }, { ...actions, waitlist: undefined });
    expect(hrefs(html)).toContain("/login"); // (the home page's header; the buttons of the early-access card are the same either way)
    expect(html).not.toContain('id="demo"');
  });

  it("the form is not drawn on the live website until WAITLIST_API_BASE names the production API", () => {
    vi.stubEnv("WAITLIST_API_BASE", "");
    const html = render("en", { kind: "home" });
    expect(html).not.toContain('id="demo"');
    expect(hrefs(html)).not.toContain("#demo");
  });

  it("the form is not drawn when the waitlist is switched off, and the buttons then lead to the contact page", () => {
    vi.stubEnv("WAITLIST", "off");
    const html = render("en", { kind: "home" });
    expect(html).not.toContain('id="demo"');
    expect(hrefs(html)).not.toContain("#demo");
  });
});

describe("Opening soon — join early access", () => {
  it.each(SITE_LANGS)("%s: one headline, one line, the form, no way into the app", (lang) => {
    const html = renderToStaticMarkup(<OpeningSoon lang={lang} waitlist={vi.fn()} />);
    const d = siteDict(lang);
    expect(html.match(/<h1[\s>]/g)).toHaveLength(1);
    expect(text(html)).toContain(d["soon.title"]);
    expect(text(html)).toContain(d["soon.sub"]);
    expect(html).toContain('data-part="waitlist"');
    for (const bad of ["/signup", "/login", "/app"]) expect(hrefs(html).filter((h) => h === bad || h.startsWith(`${bad}/`))).toEqual([]);
  });
  it("the English headline is the one the owner asked for", () => {
    expect(siteDict("en")["soon.title"]).toBe("Opening soon — join early access");
  });
});
