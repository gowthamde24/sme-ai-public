import { describe, expect, it } from "vitest";

import site from "@/i18n/strings/site.json";

import guide from "./dev-guide.json";
import docs from "./dev-docs.json";
import industries from "./industry-pages.i18n.json";
import industriesEn from "./industry-pages.json";
import packs from "./site-packs.generated.json";
import strip from "./connector-strip.json";

/**
 * What the public website may not say (site audit, 22 Dec 2026). A call never saves a visit by itself: the assistant asks for the day and time, the owner sees the request and confirms the visit with one press
 * (services/ai-api/app/today/service.py: "A caller wants to visit ... Book it in Visits"). And no WhatsApp message goes out by itself during or after a call: a person sends it.
 */
const BOOKED: Readonly<Record<string, RegExp>> = {
  en: /\bvisits? (is |are )?booked\b|\bbooked (into|for)\b|\bbooks? (a |an |campus |fitting |trial |store )*(visit|appointment|session|slot)s?\b|\bslot confirmed\b/i,
  te: /బుక్ (అయింది|అవుతుంది|చేస్తుంది|చేశాం|చేశాను)|ఫిక్స్ చేశాను/,
  hi: /बुक (हो गई|हो गया|हो जाती|कर दिया|करता है|करेगा|किया जाता)|पक्का कर दिया|विज़िट बुक$/,
  kn: /ಬುಕ್ (ಆಗಿದೆ|ಆಯಿತು|ಆಗುತ್ತದೆ|ಮಾಡುತ್ತದೆ|ಮಾಡಲಿದೆ|ಮಾಡಿದ್ದೀನಿ)|ಫಿಕ್ಸ್ (ಮಾಡಿದ್ದೀನಿ|ಆಯಿತು)/,
};
const SENT: Readonly<Record<string, RegExp>> = {
  en: /(?<!\byou )\b(sent|sends?|confirmed) [^.?!]*\bon WhatsApp\b|\b(photos|details)\b[^.?!]* go on WhatsApp\b(?! when you send)/i,
  te: /WhatsApp ?లో [^.?!]*(పంపాం|పంపుతాను|పంపిస్తాను|పంపమంటారా|కన్ఫర్మ్ చేశాం)/,
  hi: /WhatsApp पर [^।?!]*(भेजी|भेज देती|भेज दूँ|कन्फ़र्म किया)/,
  kn: /ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ [^.?!]*(ಕಳಿಸ್ತೀನಿ|ಕಳಿಸಲಾ|ಕಳುಹಿಸಲಾಗಿದೆ|ಕನ್ಫರ್ಮ್ ಆಗಿದೆ)/,
};
const LANGS = ["en", "te", "hi", "kn"] as const;
type Texts = Record<string, string>;

/** Every text of a plain data object with the place it stands. */
function texts(x: unknown, at = ""): [string, string][] {
  if (typeof x === "string") return [[at, x]];
  if (typeof x !== "object" || x === null) return [];
  return Object.entries(x).flatMap(([k, v]) => texts(v, at ? `${at}.${k}` : k));
}

/** The groups of site words that the public pages draw today (older groups in the file are drawn nowhere). */
const DRAWN = /^(post\.)?(v9\.(wit|jobs|guard|cmp|how|out|thing|faq|setup|strip|trades)\.|hm\.w\.|ld\.(s|pack)\.|how\.)/;

describe("the public website promises no booking and no WhatsApp message that the assistant does not make by itself", () => {
  it.each(LANGS)("the home, how-it-works and business type words (%s)", (lang) => {
    const drawn = Object.entries(site as unknown as Record<string, Texts>).filter(([k]) => DRAWN.test(k));
    expect(drawn.length).toBeGreaterThan(100);
    const bad = drawn.filter(([, v]) => BOOKED[lang].test(v[lang]) || SENT[lang].test(v[lang])).map(([k, v]) => `${k}: ${v[lang]}`);
    expect(bad).toEqual([]);
  });

  it.each(LANGS)("the business type pages and their Google texts (%s)", (lang) => {
    const own = texts(packs).filter(([at]) => at.endsWith(`.${lang}`));
    expect(own.length).toBeGreaterThan(100);
    expect(own.filter(([, v]) => BOOKED[lang].test(v)).map(([at, v]) => `${at}: ${v}`)).toEqual([]);
  });

  it.each(LANGS)("the trade pages, their Google texts and their example calls (%s)", (lang) => {
    const own = texts(lang === "en" ? industriesEn.industries : (industries as unknown as Record<string, unknown>)[lang]).filter(([at]) => /\b(headline|sub|meta\w*|call)\b/.test(at));
    expect(own.length).toBeGreaterThan(60);
    expect(own.filter(([, v]) => BOOKED[lang].test(v) || SENT[lang].test(v)).map(([at, v]) => `${at}: ${v}`)).toEqual([]);
  });

  it("names the limits and rules as the product has them (site audit, 22 Dec 2026)", () => {
    const en = site as unknown as Record<string, Texts>;
    expect(en["v9.guard.26"].en).toBe("Weekly calls per customer"); // callsettings: max_calls_per_customer_per_week
    expect(en["how.habits.3"].en).toMatch(/^A daily message limit for each customer/); // the daily limit counts messages (message_daily_limit), not calls
    // numbers are not checked against the national registry (the help article says so): only a number marked as Do-Not-Disturb is not called
    for (const [at, v] of texts([guide, docs])) expect(v, at).not.toMatch(/Do-Not-Disturb list all apply/);
    expect(JSON.stringify(packs)).not.toMatch(/marks and progress/); // no such message exists in the product
  });
  it("names the connected tools as they work at launch (C1's evidence, 22 Dec 2026)", () => {
    const all = JSON.stringify([site, strip.rows, packs, industries, industriesEn, guide, docs]); // (the strip's note for developers may name it)
    expect(all).not.toMatch(/Google Calendar/); // off in production until Google's app review: not on the site at all, not even as "soon"
    expect(strip.rows[0].names).not.toContain("Salesforce"); // needs our setup: never under "Works with"
    for (const [at, v] of texts([site, packs, industries, industriesEn])) expect(v, at).not.toMatch(/\brows? (are )?added (for you|for each call)|\bevery call (goes|is sent) to\b/i); // leads (and booked visits), never every call
  });
});
