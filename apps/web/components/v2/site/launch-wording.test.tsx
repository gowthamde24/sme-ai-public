// @vitest-environment node
import { readFileSync } from "node:fs";
import path from "node:path";

import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { siteT } from "@/i18n/site";
import { BUSINESS_FACTS, type BusinessFacts } from "@/lib/site/business";
import { INDUSTRY_LANGS, INDUSTRY_PAGES } from "@/lib/site/industries";
import { industryIn } from "@/lib/site/industry-words";
import { CLAIM_LEVEL, hasPrelaunchMarker, launchedData, launchedText, LIVE, markNotLive, PRODUCT_CLAIMS, packTextLevel, WHATSAPP_LEVELS, type WhatsappLevel } from "@/lib/site/launch-words";
import { appHostFor } from "@/lib/site/login-url";
import { SITE_PACKS } from "@/lib/site/packs";
import { pageText } from "@/lib/seo/site-metadata";
import { WAITLIST_FORM_LANGS, WAITLIST_LANGS } from "@/lib/waitlist/types";

import { FactsBlock } from "./ContactPage";
import { SitePage } from "./SitePage";
import { IndustryPage } from "./v9/IndustryPage";

afterEach(() => vi.unstubAllEnvs());
const actions = { contactChat: vi.fn(), quoteChat: vi.fn(), chatAvailable: false, waitlist: vi.fn(), talk: vi.fn() } as never;
const page = (target: Parameters<typeof SitePage>[0]["target"], launched: boolean, lang: "en" | "te" | "hi" | "kn" = "en") => renderToStaticMarkup(<SitePage lang={lang} target={target} actions={actions} launched={launched} />);
const textOf = (html: string) => html.replace(/<[^>]+>/g, " ");

describe("M3: the pre-launch markers go after the LAUNCH button, and stay before it", () => {
  it("launchedText takes out (opening soon), (soon) and 'Being set up:' in the four languages", () => {
    expect(launchedText("AI assistant for clinics (opening soon) | Stack19")).toBe("AI assistant for clinics | Stack19");
    expect(launchedText("chases follow-ups (soon). You approve")).toBe("chases follow-ups. You approve");
    expect(launchedText("Being set up: it will answer calls")).toBe("It will answer calls");
    expect(launchedText("ಟೆಕ್ಸ್‌ಟೈಲ್ ಅಂಗಡಿಗಳಿಗೆ ಎಐ ಅಸಿಸ್ಟೆಂಟ್ (ಬೇಗ ಬರಲಿದೆ) | Stack19")).not.toContain("ಬೇಗ");
    expect(launchedText("a free trial class")).toBe("a free trial class");
  });
  it("every trade page, in every language: the title and description carry the marker before LAUNCH and none after it; the call heading and the pricing line change", () => {
    for (const lang of INDUSTRY_LANGS) {
      for (const p of INDUSTRY_PAGES) {
        const before = industryIn(p.slug, lang)!;
        const after = industryIn(p.slug, lang, true)!;
        expect(hasPrelaunchMarker(before.industry.metaTitle), `${lang} ${p.slug} title before`).toBe(true);
        expect(hasPrelaunchMarker(after.industry.metaTitle), `${lang} ${p.slug} title after`).toBe(false);
        expect(hasPrelaunchMarker(after.industry.metaDescription), `${lang} ${p.slug} description after`).toBe(false);
      }
      const before = industryIn("clinics", lang)!.ui;
      const after = industryIn("clinics", lang, true)!.ui;
      expect(after.callTitle).not.toBe(before.callTitle);
      expect(after.pricingLine).not.toBe(before.pricingLine);
      expect(after.pricingLine).toContain("₹499");
      expect(after.pricingLine).toContain("30");
      expect(after.pricingLine).not.toMatch(/%|₹ ?50\b|₹ ?100\b/);
    }
    expect(industryIn("clinics", "en", true)!.ui.callTitle).toBe("An example of a call");
    expect(industryIn("clinics", "en")!.ui.callTitle).toContain("calls are not on yet");
  });
  it("the trade page after LAUNCH: Start free to the sign-up in the header, the hero and the closing card; no early-access mail", () => {
    const { industry, ui } = industryIn("clinics", "en", true)!;
    const html = renderToStaticMarkup(<IndustryPage industry={industry} ui={ui} lang="en" t={siteT("en", true)} start="/signup" />);
    expect(html).toMatch(/<a href="\/signup"[^>]*data-part="hero-cta"/);
    expect(html).toMatch(/<a href="\/signup"[^>]*data-part="start-free"/);
    expect(html).toMatch(/href="\/signup"[^>]*class="hdr-cta"/);
    expect(html).not.toMatch(/early access/i);
    expect(html).not.toContain("calls are not on yet");
    const before = renderToStaticMarkup(<IndustryPage industry={industryIn("clinics", "en")!.industry} ui={industryIn("clinics", "en")!.ui} lang="en" t={siteT("en")} />);
    expect(before).toContain("calls are not on yet");
    expect(before).not.toMatch(/href="\/signup"/);
  });
  it("a business type's page after LAUNCH: no (soon) but on what is not live yet, no 'no owner has checked', no waiting-list form, Start free to the sign-up", () => {
    vi.stubEnv("WAITLIST", "1");
    const before = page({ kind: "pack", slug: "construction" }, false);
    expect(before).toContain('data-part="not-checked"');
    const after = page({ kind: "pack", slug: "construction" }, true);
    expect(after).not.toContain('data-part="not-checked"');
    expect(textOf(after)).not.toMatch(/early access|No owner of this kind/i);
    expect(hasPrelaunchMarker(textOf(after))).toBe(false);
    expect(after).toMatch(/href="\/signup"/);
    for (const p of SITE_PACKS) expect(hasPrelaunchMarker(JSON.stringify(launchedData(p))), p.slug).toBe(false);
  });
  it("the page titles follow the switch (a business type's title, the pricing description)", () => {
    const pack = SITE_PACKS.find((p) => JSON.stringify(p.meta.title).includes("(soon)"))!;
    expect(pageText("en", { kind: "pack", slug: pack.slug }).title).toContain("(soon)");
    expect(hasPrelaunchMarker(pageText("en", { kind: "pack", slug: pack.slug }, true).title)).toBe(false);
    expect(pageText("en", { kind: "page", page: "pricing" }).description).toMatch(/early access/i);
    expect(pageText("en", { kind: "page", page: "pricing" }, true).description).not.toMatch(/early access/i);
  });
  it("help after LAUNCH: billing and sources say how it works now; no percentage in the new words", () => {
    const before = page({ kind: "article", slug: "billing-and-credits" }, false);
    expect(before).toContain("When payments open");
    const after = page({ kind: "article", slug: "billing-and-credits" }, true);
    expect(after).not.toContain("When payments open");
    expect(after).toContain("from ₹100");
    expect(textOf(after)).not.toMatch(/\d+%/);
    expect(page({ kind: "article", slug: "connect-lead-sources" }, true)).toContain("Facebook and Instagram lead ads are not open yet"); // still true at LAUNCH (21 Dec 2026)
  });
  it("the pricing page after LAUNCH names the 30-credit e-mail start, never a phone step", () => {
    const after = textOf(page({ kind: "page", page: "pricing" }, true));
    expect(after).toContain("Start free with 30 credits when you sign up with your e-mail");
    expect(after).not.toMatch(/phone (check|step)|₹ ?50 /i);
  });
  it("the same words in Telugu, Hindi and Kannada (Kannada in Kannada letters, English plurals)", () => {
    expect(page({ kind: "page", page: "pricing" }, true, "te")).toContain("30 క్రెడిట్స్");
    expect(page({ kind: "page", page: "pricing" }, true, "hi")).toContain("30 क्रेडिट");
    const kn = textOf(page({ kind: "page", page: "pricing" }, true, "kn"));
    expect(kn).toContain("30 ಕ್ರೆಡಿಟ್ಸ್");
    expect(kn).not.toContain("ಕರೆಗಳು");
  });
});

describe("M6: the sign-up path after LAUNCH", () => {
  it("every utility page's header button goes to the app's sign-up after LAUNCH (website mode, as on stack19.com), and stays as it was before", () => {
    vi.stubEnv("SITE_MODE", "website");
    vi.stubEnv("WAITLIST", "1");
    const appSignup = /href="https:\/\/app\.stack19\.com\/signup"[^>]*class="hdr-cta"/;
    for (const target of [{ kind: "page", page: "help" }, { kind: "page", page: "contact" }, { kind: "pack", slug: "construction" }] as const) {
      expect(page(target, true), JSON.stringify(target)).toMatch(appSignup);
      expect(page(target, false), JSON.stringify(target)).not.toMatch(appSignup);
    }
  });
  it("stack19.com/login and /signup go to the app's host, the rest of the address kept; other closed addresses stay", () => {
    expect(appHostFor("/login", "https://app.stack19.com/login")).toBe("https://app.stack19.com/login");
    expect(appHostFor("/signup?type=clinic", "https://app.stack19.com/login")).toBe("https://app.stack19.com/signup?type=clinic");
    expect(appHostFor("/login?next=%2Fapp", "https://app.stack19.com/login")).toBe("https://app.stack19.com/login?next=%2Fapp");
    expect(appHostFor("/app", "https://app.stack19.com/login")).toBeNull();
    expect(appHostFor("/setup", "https://app.stack19.com/login")).toBeNull();
    expect(appHostFor(null, "https://app.stack19.com/login")).toBeNull();
  });
});

describe("M4, M5: one place for the business facts; a fact that is not known has no line", () => {
  it("the owner's facts (16 Dec 2026): support hours, a 48-hour reply, the GSTIN of our invoices, and the Grievance Officer as the Privacy Policy names him", () => {
    expect(BUSINESS_FACTS).toEqual({ supportEmail: "support@stack19.com", supportHours: "facts.hours.monsat", replyHours: 48, gstin: "37DVWPR5880P1Z0", grievanceOfficer: { name: "SODANAPALLI GOWTHAM REDDY", email: "privacy@stack19.com", replyDays: 30 } });
    const en = renderToStaticMarkup(<FactsBlock t={siteT("en")} />);
    for (const v of ["support@stack19.com", "Monday to Saturday, 10:00 to 19:00 (India time)", "within 48 hours", "SODANAPALLI GOWTHAM REDDY", "privacy@stack19.com", "within 30 days"]) expect(en, v).toContain(v);
    expect(en).not.toContain("37DVWPR5880P1Z0"); // the GSTIN is company information on the contact page, not part of the support block (owner, 27 Dec 2026)
    const te = renderToStaticMarkup(<FactsBlock t={siteT("te")} />);
    expect(te).toContain("48 గంటల్లోపు"); // every language says the hours and the reply time in its own words
    expect(te).toContain("గ్రీవెన్స్ ఆఫీసర్");
  });
  it("a fact that is not known has no line", () => {
    const none: BusinessFacts = { supportEmail: "support@stack19.com", supportHours: null, replyHours: null, gstin: null, grievanceOfficer: { name: null, email: null, replyDays: null } };
    const html = renderToStaticMarkup(<FactsBlock t={siteT("en")} facts={none} />);
    expect(html).toContain("support@stack19.com");
    expect(html).not.toMatch(/data-fact=|Grievance officer|GSTIN/);
    expect(renderToStaticMarkup(<FactsBlock t={siteT("en")} facts={{ ...none, grievanceOfficer: { name: null, email: "g@example.test", replyDays: null } }} />)).not.toContain('data-fact="grievance-name"');
  });
  it("contact shows the block and support@ (not hello@); the footer has no support line, hours or GSTIN (owner, 27 Dec 2026); help links to the block", () => {
    const contact = page({ kind: "page", page: "contact" }, false);
    expect(contact).toContain('id="support"');
    expect(contact).toContain('data-part="facts"');
    expect(contact.slice(0, contact.indexOf('class="ftr"'))).toContain("37DVWPR5880P1Z0"); // company information, once, on the contact page
    expect(contact).not.toContain("hello@stack19.com");
    const foot = contact.slice(contact.indexOf('class="ftr"'));
    expect(foot).not.toContain('data-part="footer-facts"');
    expect(foot).not.toMatch(/GSTIN|37DVWPR|Monday to Saturday/);
    expect(foot).toContain('data-part="footer-copy"');
    expect(foot).toContain('data-part="footer-legal"');
    expect(contact).toContain("mailto:support@stack19.com");
    const help = page({ kind: "page", page: "help" }, false);
    expect(help).toContain('data-part="help-facts"');
    expect(help).toContain("/contact#support");
    expect(help).toContain("support@stack19.com");
    expect(help).not.toContain("hello@stack19.com");
  });
});

describe("S9: the waiting-list form offers the four languages", () => {
  it("en, te, hi, kn only (the API still takes the six)", () => {
    expect([...WAITLIST_FORM_LANGS]).toEqual(["en", "te", "hi", "kn"]);
    expect(WAITLIST_LANGS).toContain("ta");
    // every form that lists the languages reads the four (the form itself is a lazy island, so its source is checked)
    for (const f of ["components/v2/site/WaitlistSection.tsx", "components/v2/site/v9/V9Home.tsx", "components/v2/site/v9/generated.tsx"]) {
      const src = readFileSync(path.join(process.cwd(), f), "utf8");
      expect(src, f).toContain("WAITLIST_FORM_LANGS.map(");
      expect(src, f).not.toMatch(/\bWAITLIST_LANGS\b/);
    }
  });
});

describe("what is not live at LAUNCH keeps '(soon)' (21 Dec 2026: a shop's own WhatsApp number, Meta lead ads)", () => {
  it("the mark goes right after the name, in each language, once; a question of a customer and a text without the name stay as they are", () => {
    expect(markNotLive("It will answer clinic calls and WhatsApp in Telugu.")).toBe("It will answer clinic calls and WhatsApp (soon) in Telugu.");
    expect(markNotLive("Calls and WhatsApp messages will be answered.")).toBe("Calls and WhatsApp messages (soon) will be answered.");
    expect(markNotLive("An enquiry arrives from a Meta lead ad or WhatsApp.")).toBe("An enquiry arrives from a Meta lead ad (soon) or WhatsApp (soon).");
    expect(markNotLive("వివరాలు వాట్సాప్‌లో వెళ్తాయి")).toBe("వివరాలు వాట్సాప్‌లో (త్వరలో) వెళ్తాయి");
    expect(markNotLive("कॉल और WhatsApp एक ही लिस्ट में")).toBe("कॉल और WhatsApp (जल्द) एक ही लिस्ट में");
    expect(markNotLive("ಕಾಲ್, ವಾಟ್ಸಾಪ್ ಒಂದೇ ಪಟ್ಟಿಯಲ್ಲಿ")).toBe("ಕಾಲ್, ವಾಟ್ಸಾಪ್ (ಬೇಗ ಬರಲಿದೆ) ಒಂದೇ ಪಟ್ಟಿಯಲ್ಲಿ");
    expect(markNotLive("Can I order on WhatsApp and pay on delivery? It will answer from your list.")).toBe("Can I order on WhatsApp and pay on delivery? It will answer from your list.");
    expect(markNotLive("Your assistant answers every call.")).toBe("Your assistant answers every call.");
  });
  it("every trade page in the four languages marks WhatsApp after LAUNCH and never promises it as working", () => {
    for (const lang of INDUSTRY_LANGS)
      for (const p of INDUSTRY_PAGES) {
        const { industry } = industryIn(p.slug, lang, true)!;
        for (const text of [industry.headline, industry.sub, industry.metaDescription, ...industry.sections.map((x) => x.text)]) expect(markNotLive(text), `${lang} ${p.slug}`).toBe(text);
      }
  });
  it("the site's own product claims are marked after LAUNCH and unchanged before it; how to reach us on WhatsApp has no mark", () => {
    // with nothing proven (the shipped switches say receive and send are on since 26 Dec: the per-level tests below cover those)
    const nothing = { receive: false, send: false, auto: false, photos: false };
    const shipped = { ...LIVE.whatsapp };
    Object.assign(LIVE.whatsapp, nothing);
    try {
      for (const lang of ["en", "te", "hi", "kn"] as const)
        for (const key of PRODUCT_CLAIMS) {
          if (key.startsWith("pub.")) continue;
          expect(siteT(lang, true)(key as never), `${lang} ${key}`).toMatch(/\((soon|త్వరలో|जल्द|ಬೇಗ ಬರಲಿದೆ)\)/);
        }
    } finally {
      Object.assign(LIVE.whatsapp, shipped);
    }
    expect(siteT("en")("v9.strip.1")).toBe("Calls and WhatsApp in one list");
    expect(siteT("en", true)("contact.title")).toBe("Talk to us on WhatsApp");
  });
});

describe("WhatsApp goes live in levels (planner, 22 Dec 2026): receive, send, auto, photos, each by its own proof", () => {
  const SOON_MARK = /\((soon|త్వరలో|जल्द|ಬೇಗ ಬರಲಿದೆ)\)/;
  const LANGS = ["en", "te", "hi", "kn"] as const;
  const withLive = (on: Partial<Record<WhatsappLevel, boolean>>, run: () => void) => {
    const before = { ...LIVE.whatsapp };
    Object.assign(LIVE.whatsapp, { receive: false, send: false, auto: false, photos: false }, on); // each case starts from "nothing proven" whatever the shipped switches say
    try {
      run();
    } finally {
      Object.assign(LIVE.whatsapp, before);
    }
  };
  // the WhatsApp claims of the site's own words (public.json keys are not in the site translator)
  const siteKeys = (level: WhatsappLevel) => Object.keys(CLAIM_LEVEL).filter((k) => CLAIM_LEVEL[k] === level && !k.startsWith("pub."));

  it("receive and send are on (proofs 26 Dec); auto, photos and Meta stay off", () => {
    expect(LIVE.whatsapp).toEqual({ receive: true, send: true, auto: false, photos: false });
    expect(LIVE.meta).toBe(false);
  });

  it("every claim has its level; follow-ups need a send, never 'auto' (they are drafts a person sends); after a call a person sends the details", () => {
    for (const key of Object.keys(CLAIM_LEVEL)) expect(PRODUCT_CLAIMS.has(key), key).toBe(true);
    expect(CLAIM_LEVEL["v9.pricing.29"]).toBe("send");
    expect(CLAIM_LEVEL["v9.price.inc.5"]).toBe("send");
    expect(CLAIM_LEVEL["hm.w.1.d"]).toBe("receive"); // "Brings leads … into one list, and answers your calls" (Meta keeps its own mark)
    expect(CLAIM_LEVEL["hm.w.4.d"]).toBe("photos");
    expect(CLAIM_LEVEL["v9.jobs.answer.c1"]).toBe("send");
    expect(CLAIM_LEVEL["v9.jobs.followup.c2"]).toBe("auto");
    for (const level of WHATSAPP_LEVELS) expect(siteKeys(level).length, level).toBeGreaterThan(0);
  });

  it("a level that is on takes '(soon)' away from its own claims only, in the four languages", () => {
    for (const on of WHATSAPP_LEVELS)
      withLive({ [on]: true }, () => {
        for (const lang of LANGS)
          for (const level of WHATSAPP_LEVELS)
            for (const key of siteKeys(level)) {
              const text = siteT(lang, true)(key as never);
              // hm.w.1.d and ld.pack.textiles.1 also name Meta lead ads, which keep their own mark
              const waMarked = SOON_MARK.test(text.replace(/(Meta|Facebook|మెటా|ఫేస్‌బుక్|मेटा|फ़ेसबुक|ಮೆಟಾ|ಫೇಸ್‌ಬುಕ್)[^,.।]*?\((soon|త్వరలో|जल्द|ಬೇಗ ಬರಲಿದೆ)\)/g, ""));
              expect(waMarked, `${on} on: ${lang} ${key} (${level}) :: ${text}`).toBe(level !== on);
            }
      });
  });

  it("a text with no key (trade pages, business types) keeps '(soon)' until every level is on", () => {
    const line = "Details go on WhatsApp after the call.";
    withLive({ receive: true, send: true, auto: true }, () => expect(markNotLive(line)).toBe("Details go on WhatsApp (soon) after the call."));
    withLive({ receive: true, send: true, auto: true, photos: true }, () => expect(markNotLive(line)).toBe(line));
    expect(markNotLive(line)).toBe("Details go on WhatsApp (soon) after the call.");
  });

  it("a business-type text with its own level (PACK_TEXT_LEVEL) loses '(soon)' when that level is on; texts promising automatic answers keep it", () => {
    const pack = SITE_PACKS.find((p) => packTextLevel(p.meta.title.en))!;
    expect(pack, "a business type with a level of its own").toBeTruthy();
    const level = packTextLevel(pack.meta.title.en)!;
    const title = (): string => (launchedData(pack) as typeof pack).meta.title.en;
    const description = (): string => (launchedData(pack) as typeof pack).meta.description.en;
    withLive({}, () => expect(title()).toContain("WhatsApp enquiries (soon)"));
    withLive({ [level]: true }, () => {
      expect(title()).not.toContain("(soon)");
      expect(pageText("en", { kind: "pack", slug: pack.slug }, true).title).not.toContain("(soon)");
      // the description answers automatically ("answers saree enquiries on WhatsApp, shows your catalogue"): auto and photos
      expect(description()).toContain("WhatsApp (soon)");
    });
    // receive alone is not the level of that text (it needs a person to send)
    withLive({ receive: level !== "receive" }, () => expect(title()).toContain("(soon)"));
  });

  it("a text that only says enquiries arrive from WhatsApp loses '(soon)' with receive on; one promising automatic answers or replies keeps it", () => {
    const arrives = "Every enquiry from your shop's WhatsApp number lands in one list.";
    const automatic = "It will answer calls and WhatsApp in four languages.";
    withLive({}, () => expect(markNotLive(arrives, "receive")).toContain("(soon)"));
    withLive({ receive: true }, () => {
      expect(markNotLive(arrives, "receive")).toBe(arrives);
      expect(markNotLive(automatic)).toContain("WhatsApp (soon)");
      expect(markNotLive(automatic, "auto")).toContain("WhatsApp (soon)");
    });
  });
});
