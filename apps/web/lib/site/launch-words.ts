/**
 * The pre-launch markers in the trade pages' and the business types' own words (M3, 16 Dec 2026): "(opening soon)" and "(soon)" in the titles and the feature lines, "Being set up:" at the start of a trade page's description,
 * each in English, Telugu, Hindi and Kannada. After the LAUNCH button they are taken out (calls, inbound and outbound, are live then); before it the words stay exactly as they are. Pure: no request API.
 */

const SOON = /\s?\((?:opening soon|soon|త్వరలో|जल्द|ಬೇಗ ಬರಲಿದೆ|விரைவில்)\)/g;

/**
 * What is NOT live at LAUNCH (21 Dec 2026, C1's read of production): a shop's own WhatsApp number with the assistant answering on it (no new business has connected one, automatic replies are off), and Meta lead ads (switched off).
 * After LAUNCH a page that names one of them as something the product does says "(soon)" right after the name. PROVEN LIVE LATER: set it to true here and release the site; nothing else changes.
 */
export const LIVE = { whatsapp: false, meta: false };
const SOON_IN = { te: "(త్వరలో)", hi: "(जल्द)", kn: "(ಬೇಗ ಬರಲಿದೆ)", ta: "(விரைவில்)", en: "(soon)" };
const soonFor = (text: string): string =>
  /[\u0C00-\u0C7F]/.test(text) ? SOON_IN.te : /[\u0900-\u097F]/.test(text) ? SOON_IN.hi : /[\u0C80-\u0CFF]/.test(text) ? SOON_IN.kn : /[\u0B80-\u0BFF]/.test(text) ? SOON_IN.ta : SOON_IN.en;
/** The name as each language writes it, with the ending joined to it ("WhatsAppలో", "ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ", "WhatsApp-இல்") and, in English, the noun it goes with ("WhatsApp messages"). */
const WHATSAPP = /(?:WhatsApp|వాట్సాప్|व्हाट्सऐप|वॉट्सऐप|ವಾಟ್ಸಾಪ್|வாட்ஸ்அப்)(?:-?[\u0C00-\u0C7F\u0C80-\u0CFF\u0B80-\u0BFF\u200C]+)?(?: (?:messages?|enquir(?:y|ies)|follow-ups?|details|replies))?/;
const META = /(?:Meta|Facebook|మెటా|ఫేస్‌బుక్|मेटा|फ़ेसबुक|ಮೆಟಾ|ಫೇಸ್‌ಬುಕ್) (?:lead ads?|leads?(?: forms?)?|ads?|(?:लीड|లీడ్|ಲೀಡ್)[^\s,.।()]*(?: (?:ऐड|विज्ञापन|फ़ॉर्म|యాడ్|ఫామ్|ఫారమ్|ಆ್ಯಡ್|ಫಾರ್ಮ್)[^\s,.।()]*)?|(?:ऐड|विज्ञापन|యాడ్|ಆ್ಯಡ್)[^\s,.।()]*)/;

/** One product claim with "(soon)" after the first name in it that is not live yet. A text without such a name, or already marked, is as it was. */
export function markNotLive(text: string): string {
  if (new RegExp(SOON.source).test(text)) return text;
  let out = text;
  // a customer's own question on the page ("Can I order on WhatsApp ...?") is not a claim of ours
  if (!LIVE.whatsapp) out = out.replace(WHATSAPP, (name: string, at: number) => (/^[^.!?।]*\?/.test(text.slice(at + name.length)) ? name : `${name} ${soonFor(text)}`));
  if (!LIVE.meta) out = out.replace(META, (name) => `${name} ${soonFor(text)}`);
  return out;
}

/** The site's own words (site.json, public.json) that say what the PRODUCT does on WhatsApp or with Meta lead ads. Not here: how to reach us on WhatsApp (that works), prices per message, trademarks, sample conversations. */
export const PRODUCT_CLAIMS: ReadonlySet<string> = new Set([
  "how.sub", "hm.w.1.d", "hm.w.4.n", "hm.w.4.d", "ld.s.3.t", "ld.s.3.d", "ld.pack.textiles.1", "ld.pack.textiles.3", "ld.pack.construction_materials.1",
  "v9.v2.works.fb", "v9.how.2", "v9.wit.3", "v9.pricing.29", "v9.setup.notice", "v9.faq.a0", "v9.faq.a2", "v9.price.inc.5", "v9.price.fine", "v9.hub.meta", "v9.strip.1", "v9.conn.fb", "pp.d.row.whatsapp",
  "pub.price.l.channels", "pub.price.use.wa.t",
]);
/** A key's after-launch words, marked where the product claim names something not live. A one-name label in another language ("Meta लीड विज्ञापन") gets the mark at its end. */
export function claimAfterLaunch(key: string, text: string): string {
  if (!PRODUCT_CLAIMS.has(key)) return text;
  const marked = markNotLive(text);
  return marked === text && !new RegExp(SOON.source).test(text) && !LIVE.meta && /Meta|Facebook/.test(text) ? `${text} ${soonFor(text)}` : marked;
}

const SETTING_UP = /^(?:Being set up|ఇంకా సెటప్ అవుతోంది|अभी सेटअप हो रहा है|ಇನ್ನೂ ಸೆಟಪ್ ಆಗುತ್ತಿದೆ):\s*/;

/** One text with the markers taken out (and the first letter of what follows "Being set up:" made a capital); what is not live yet keeps or gets its "(soon)" (`markNotLive`). */
export function launchedText(text: string): string {
  const rest = text.replace(SOON, "");
  const set = rest.match(SETTING_UP);
  if (!set) return markNotLive(rest);
  const after = rest.slice(set[0].length);
  return markNotLive(after.charAt(0).toUpperCase() + after.slice(1));
}

/** Does a text carry a pre-launch marker? (The tests use it to prove the after-launch words have none.) */
export const hasPrelaunchMarker = (text: string): boolean => {
  const rest = text.replace(new RegExp(`(${WHATSAPP.source}|${META.source})\\s?\\((?:soon|త్వరలో|जल्द|ಬೇಗ ಬರಲಿದೆ|விரைவில்)\\)`, "g"), "$1"); // the mark of something not live yet is not a pre-launch marker
  return new RegExp(SOON.source).test(rest) || SETTING_UP.test(rest);
};

/** Every string of a plain data object (a business type's landing words) with the markers taken out. */
export function launchedData<T>(data: T): T {
  return JSON.parse(JSON.stringify(data), (_k, v: unknown) => (typeof v === "string" ? launchedText(v) : v)) as T;
}
