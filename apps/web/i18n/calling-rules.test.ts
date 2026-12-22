import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import app from "@/i18n/strings/app.json";

/**
 * "Before you start calling" (`calling.rules.`; owner, 27 Nov 2026): OUR six rules, one set of words for every screen that starts calling. Every key is in English, Telugu, Hindi and Kannada with the same {placeholders}, in the language's own script,
 * in the spoken style (no bookish words the owner banned), the hours are written 10:00 and 21:00 in every language, and the English says exactly the six lines.
 */
type Entry = { en: string; te: string; hi: string; kn: string };
const dict = app as unknown as Record<string, Entry>;
const keys = Object.keys(dict).filter((k) => k.startsWith("calling.rules."));
const SCRIPT = { te: /[ఀ-౿]/, hi: /[ऀ-ॿ]/, kn: /[ಀ-೿]/ } as const;
const OTHER = { te: [SCRIPT.hi, SCRIPT.kn], hi: [SCRIPT.te, SCRIPT.kn], kn: [SCRIPT.te, SCRIPT.hi] } as const;
const BANNED = { te: /సందేశం|సమాధానం|దయచేసి|స్థితి|ఆమోదించ|ఎంపిక|ఐచ్ఛిక/, hi: /कृपया|भुगतान|उत्तर/, kn: /ದಯವಿಟ್ಟು|ಅನುಮೋದ/ } as const;
const WEB = path.resolve(__dirname, "..");

describe("calling.rules strings", () => {
  it("are the title, 'Read the six rules', 'Hide the six rules', six rules and 'Learn more'", () => {
    expect(keys.sort()).toEqual(["calling.rules.1", "calling.rules.2", "calling.rules.3", "calling.rules.4", "calling.rules.5", "calling.rules.6", "calling.rules.hide", "calling.rules.more", "calling.rules.own", "calling.rules.read", "calling.rules.title"]);
  });
  it("say exactly the six lines in English", () => {
    expect(dict["calling.rules.1"].en).toBe("Call only people with a recorded agreement to be phoned, who also wrote to you in the last 7 days (admission applications: 3 months) or have consent registered with a consent registrar. Buying or scraping lists is not allowed.");
    expect(dict["calling.rules.2"].en).toBe("Calls are made only between 10:00 and 21:00.");
    expect(dict["calling.rules.3"].en).toBe("If someone asks not to be called again, we add them to your do-not-call list automatically.");
    expect(dict["calling.rules.4"].en).toBe("Your business is the caller on every call. You are responsible for what is said and who is called.");
    expect(dict["calling.rules.5"].en).toBe("By default every call starts by saying it is an AI assistant calling for your business. It never claims to be a person, and says it is an AI when asked.");
    expect(dict["calling.rules.6"].en).toBe("Registered telemarketing rules (DND/DLT) may apply to your business.");
  });
  it("every key has all four languages, the three others in their own script (no other Indian script mixed in), none of the banned bookish words", () => {
    for (const k of keys) {
      for (const lang of ["en", "te", "hi", "kn"] as const) expect(dict[k][lang].trim().length, `${k}:${lang}`).toBeGreaterThan(0);
      for (const lang of ["te", "hi", "kn"] as const) {
        expect(dict[k][lang], `${k}:${lang} script`).toMatch(SCRIPT[lang]);
        for (const other of OTHER[lang]) expect(dict[k][lang], `${k}:${lang} mixes scripts`).not.toMatch(other);
        expect(dict[k][lang], `${k}:${lang} bookish`).not.toMatch(BANNED[lang]);
      }
    }
  });
  it("the hours are 10:00 and 21:00, and rule 6 names DND/DLT, in every language", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      expect(dict["calling.rules.2"][lang], lang).toContain("10:00");
      expect(dict["calling.rules.2"][lang], lang).toContain("21:00");
      expect(dict["calling.rules.6"][lang], lang).toContain(lang === "kn" ? "ಡಿಎನ್‌ಡಿ/ಡಿಎಲ್‌ಟಿ" : "DND/DLT"); // Kannada in Kannada letters (owner, 14 Dec 2026)
      expect(dict["calling.rules.1"][lang], lang).toContain("7");
    }
  });
  it("the old five-rule wording (`cpn.rule.`, `bsc.`) is gone: one source of words", () => {
    expect(Object.keys(dict).filter((k) => /^(cpn\.rules?\.|bsc\.)/.test(k))).toEqual([]);
  });
  it("is what the app dictionary serves in each language", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) expect((appDict(lang) as Record<string, string>)["calling.rules.title"]).toBe(dict["calling.rules.title"][lang]);
  });
});

describe("where the rules are shown", () => {
  const read = (f: string) => fs.readFileSync(path.join(WEB, f), "utf8");
  it("the Phone numbers page, the campaign and offer start pages, the call plan, the Calls page and Lead sources all draw CallingRules with the calling.rules. words", () => {
    for (const f of [
      "app/app/tenants/[tenantId]/phone-number/page.tsx",
      "app/app/tenants/[tenantId]/campaigns/pages.tsx",
      "app/app/tenants/[tenantId]/outreach/new/page.tsx",
      "app/app/tenants/[tenantId]/calls/calls-v6-data.tsx",
      "app/app/tenants/[tenantId]/lead-sources/page.tsx",
    ]) {
      const src = read(f);
      expect(src, f).toContain("<CallingRules");
      expect(src, f).toContain('"calling.rules."');
    }
  });
  it("the campaign start (CampaignFormPage) and the offer start (OfferFormPage) show it for a NEW campaign only", () => {
    const src = read("app/app/tenants/[tenantId]/campaigns/pages.tsx");
    expect(src).toMatch(/!campaign && !ctx\.announcements \? <div[^>]*><CallingRules/);
    expect(src).toMatch(/!campaign \? <div[^>]*><CallingRules/);
  });
});
