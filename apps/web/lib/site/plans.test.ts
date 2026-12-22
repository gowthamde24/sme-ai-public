import { describe, expect, it } from "vitest";

import { siteDict } from "@/i18n/site";
import { LANDING_LANGS } from "@/lib/seo/site";

import { PLAN_FACTS, PUBLIC_PLANS, SHOWN_PLANS, planCrossovers, planVars, rupees } from "./plans";

describe("the three paid plans of the public site (owner's final numbers, 19 Nov 2026)", () => {
  it("are Pay per use (no monthly fee), Pro and Business at 1,999 and 5,999 a month, before 18% GST", () => {
    expect(PUBLIC_PLANS.map((p) => [p.name, p.monthly, p.minutes, p.find.included, p.find.then, p.setup])).toEqual([
      ["Pay per use", 0, null, 2, 49, "self"],
      ["Pro", 1999, 500, 10, 39, "self"],
      ["Business", 5999, 1500, 100, 29, "priority"],
    ]);
    expect(PUBLIC_PLANS.filter((p) => p.recommended).map((p) => p.name)).toEqual(["Pro"]);
    expect(PLAN_FACTS).toMatchObject({ gstPercent: 18, extraMinute: 5, extraNumber: 499, freeStart: 30, trialEmail: 30, billingSeconds: 30, numberHoldDays: 30 });
  });
  it("the public site shows Pay per use only (owner, 11 Dec 2026)", () => {
    expect(SHOWN_PLANS.map((p) => p.id)).toEqual(["payg"]);
  });
  it("cross over at about 400 and 1,300 minutes a month on calls alone", () => {
    expect(planCrossovers()).toEqual({ paygPro: 400, proBusiness: 1300 });
    expect(400 * 5).toBe(2000); // Pay per use at 400 minutes costs as much as Pro's 1,999
    expect(1999 + 800 * 5).toBe(5999);
  });
  it("formats rupees with the Indian grouping", () => {
    expect(rupees(1999)).toBe("₹1,999");
    expect(planVars()).toMatchObject({ minute: "5", number: "499", start: "30", pro: "1,999", payg_pro: "400", pro_biz: "1,300" });
  });
  it("the launch's free start (owner, 16 Dec 2026): ₹30 with a confirmed e-mail and NO phone-checked amount promised, in every language", () => {
    expect(PLAN_FACTS.freeStart).toBe(30);
    expect(PLAN_FACTS.trialEmail).toBe(30);
    expect("trialPhone" in PLAN_FACTS).toBe(false);
    expect(planVars()).not.toHaveProperty("trial_phone");
    for (const lang of LANDING_LANGS) {
      const d = siteDict(lang) as Record<string, string>;
      for (const k of ["pp.sh.9", "price.faq.5.a"]) {
        expect(d[k], `${lang} ${k}`).toContain("{trial_email}");
        expect(d[k], `${lang} ${k}`).not.toMatch(/trial_phone|verify your phone|ఫోన్ వెరిఫై|फ़ोन वेरिफ़ाई|ಫೋನ್ ವೆರಿಫೈ|phone verify/);
      }
      expect(Object.values(d).some((v) => v.includes("{trial_phone}")), lang).toBe(false);
    }
  });
  it("the pricing description names the number's and the call's own prices, in every language, and no other plan", () => {
    for (const lang of LANDING_LANGS) {
      const text = siteDict(lang)["meta.pricing.description"];
      expect(text, lang).toContain(rupees(PLAN_FACTS.extraNumber));
      expect(text, lang).toContain(rupees(PLAN_FACTS.extraMinute));
      expect(text, lang).toContain(lang === "kn" ? "ಜಿಎಸ್‌ಟಿ" : "GST"); // "excluding GST" (owner, 11 Dec 2026); Kannada in Kannada letters (14 Dec 2026)
      expect(text, lang).not.toMatch(/1,999|5,999|Business|\bPro\b/);
    }
  });
  it("no plan sentence says unlimited, and paid-plan facts carry the 'paid plans' or 'early access' words", () => {
    for (const lang of LANDING_LANGS) {
      const d = siteDict(lang);
      for (const [k, v] of Object.entries(d)) if (/^(pp|price\.faq)\./.test(k)) expect(v, `${lang} ${k}`).not.toMatch(/unlimited/i);
    }
    const en = siteDict("en");
    for (const n of [1, 2, 3, 4, 5, 6] as const) expect(en[`price.faq.${n}.a`], `faq ${n}`).toMatch(/paid plans|early access/i);
  });
});
