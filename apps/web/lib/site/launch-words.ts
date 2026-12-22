/**
 * The pre-launch markers in the trade pages' and the business types' own words (M3, 16 Dec 2026): "(opening soon)" and "(soon)" in the titles and the feature lines, "Being set up:" at the start of a trade page's description,
 * each in English, Telugu, Hindi and Kannada. After the LAUNCH button they are taken out (calls, inbound and outbound, are live then); before it the words stay exactly as they are. Pure: no request API.
 */

const SOON = /\s?\((?:opening soon|soon|త్వరలో|जल्द|ಬೇಗ ಬರಲಿದೆ|விரைவில்)\)/g;

/**
 * What is NOT live at LAUNCH (21 Dec 2026, C1's read of production): a shop's own WhatsApp number with the assistant answering on it (no new business has connected one, automatic replies are off), and Meta lead ads (switched off).
 * After LAUNCH a page that names one of them as something the product does says "(soon)" right after the name.
 * WhatsApp has four levels (planner, 22 Dec 2026), each turned on by its own proof and nothing else:
 *   receive     enquiries arrive from a shop's own WhatsApp number (proof: RC-WA-APP passed)
 *   send        a message goes out because a person pressed send (proof: RC-WA-SEND (a) and (b) passed)
 *   auto        a text answer goes out with nobody pressing anything (proof: RC-WA-SEND (c) passed AND the worker setting stays on)
 *   photos      the automatic answer itself sends catalogue photos or one's booking details when the customer asks (SEND_ON_REQUEST, off in production; needs auto and its own proof)
 * A claim with a level in CLAIM_LEVEL (site words) or PACK_CLAIM_LEVEL (a business type's own words) loses its "(soon)" when that level is true. A text with no level keeps "(soon)" until every level is true.
 * Before the LAUNCH button only the Meta mark is drawn (claimBeforeLaunch; owner, 22 Dec 2026: only Meta lead ads may say "(soon)", everywhere it is named).
 * PROVEN LIVE LATER: set the level to true here and release the app and the site; nothing else changes.
 */
export type WhatsappLevel = "receive" | "send" | "auto" | "photos";
export const WHATSAPP_LEVELS: readonly WhatsappLevel[] = ["receive", "send", "auto", "photos"];
export const LIVE: { whatsapp: Record<WhatsappLevel, boolean>; meta: boolean } = { whatsapp: { receive: true, send: true, auto: true, photos: false }, meta: false }; // receive + send: RC-WA-APP and RC-WA-SEND (a)+(b); auto: RC-WA-SEND (c) with the worker setting on (planner, in writing)
const whatsappLive = (level?: WhatsappLevel): boolean => (level ? LIVE.whatsapp[level] : WHATSAPP_LEVELS.every((l) => LIVE.whatsapp[l]));
const SOON_IN = { te: "(త్వరలో)", hi: "(जल्द)", kn: "(ಬೇಗ ಬರಲಿದೆ)", ta: "(விரைவில்)", en: "(soon)" };
const soonFor = (text: string): string =>
  /[\u0C00-\u0C7F]/.test(text) ? SOON_IN.te : /[\u0900-\u097F]/.test(text) ? SOON_IN.hi : /[\u0C80-\u0CFF]/.test(text) ? SOON_IN.kn : /[\u0B80-\u0BFF]/.test(text) ? SOON_IN.ta : SOON_IN.en;
/** The name as each language writes it, with the ending joined to it ("WhatsAppలో", "ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ", "WhatsApp-இல்") and, in English, the noun it goes with ("WhatsApp messages"). */
const WHATSAPP = /(?:WhatsApp|వాట్సాప్|व्हाट्सऐप|वॉट्सऐप|ವಾಟ್ಸಾಪ್|வாட்ஸ்அப்)(?:-?[\u0C00-\u0C7F\u0C80-\u0CFF\u0B80-\u0BFF\u200C]+)?(?: (?:messages?|enquir(?:y|ies)|follow-ups?|details|replies))?/;
const META = /(?:Meta|Facebook|మెటా|ఫేస్‌బుక్|मेटा|फ़ेसबुक|ಮೆಟಾ|ಫೇಸ್‌ಬುಕ್) (?:lead ads?|leads?(?: forms?)?|ads?|(?:लीड|లీడ్|ಲೀಡ್)[^\s,.।()]*(?: (?:ऐड|विज्ञापन|फ़ॉर्म|యాడ్|ఫామ్|ఫారమ్|ಆ್ಯಡ್|ಫಾರ್ಮ್)[^\s,.।()]*)?|(?:ऐड|विज्ञापन|యాడ్|ಆ್ಯಡ್)[^\s,.।()]*)/;

/** One product claim with "(soon)" after the first name in it that is not live yet. A text without such a name, or already marked, is as it was. `level`: what the claim's WhatsApp part needs (none: every level). */
export function markNotLive(text: string, level?: WhatsappLevel): string {
  if (new RegExp(SOON.source).test(text)) return text;
  let out = text;
  // a customer's own question on the page ("Can I order on WhatsApp ...?") is not a claim of ours
  if (!whatsappLive(level)) out = out.replace(WHATSAPP, (name: string, at: number) => (/^[^.!?।]*\?/.test(text.slice(at + name.length)) ? name : `${name} ${soonFor(text)}`));
  if (!LIVE.meta) out = out.replace(META, (name) => `${name} ${soonFor(text)}`);
  return out;
}

/**
 * The site's own words (site.json, public.json) that say what the PRODUCT does on WhatsApp or with Meta lead ads, each WhatsApp claim with the level it needs. Not here: how to reach us on WhatsApp (that works), trademarks,
 * sample conversations. No message goes out on WhatsApp after or during a call by itself (the worker sends none, app/tasks/planner.py): the call lines say a person sends the details. Follow-ups are drafts a person sends (the follow-up member keeps a due list and drafts; nothing sends by itself, C2's read of the code, 22 Dec 2026), so a follow-up claim needs "send", never "auto".
 */
export const CLAIM_LEVEL: Readonly<Record<string, WhatsappLevel>> = {
  // receiving: an enquiry arrives from WhatsApp
  "ld.pack.textiles.1": "receive", "ld.pack.construction_materials.1": "receive", "v9.strip.1": "receive", "v9.jobs.followup.c0": "receive", "hm.w.1.d": "receive",
  // a person presses send; the prices of messages; follow-ups (a person sends them: "WhatsApp follow-ups you send")
  "how.sub": "send", "v9.jobs.answer.c1": "send", "v9.wit.3": "send", "v9.pricing.29": "send", "v9.price.inc.5": "send", "v9.price.fine": "send", "pp.d.row.whatsapp": "send", "pub.price.l.channels": "send", "pub.price.use.wa.t": "send",
  // automatic: text answers, offers sent after one approval
  "v9.jobs.followup.c2": "auto", "v9.faq.a2": "auto", "v9.setup.notice": "auto", "v9.faq.a0": "auto",
  // the automatic answer sends photos or details when the customer asks
  "hm.w.4.n": "photos", "hm.w.4.d": "photos", "ld.s.3.t": "photos", "ld.s.3.d": "photos", "ld.pack.textiles.3": "photos",
};
export const PRODUCT_CLAIMS: ReadonlySet<string> = new Set([...Object.keys(CLAIM_LEVEL), "v9.v2.works.fb", "v9.hub.meta", "v9.conn.fb"]);
/** A key's after-launch words, marked where the product claim names something not live. A one-name Meta label in another language ("Meta लीड विज्ञापन") gets the mark at its end. */
export function claimAfterLaunch(key: string, text: string): string {
  if (!PRODUCT_CLAIMS.has(key)) return text;
  const marked = markNotLive(text, CLAIM_LEVEL[key]);
  // only the Meta labels (no WhatsApp level): "Meta's rates" in a WhatsApp price line is not a claim about Meta lead ads
  return marked === text && !(key in CLAIM_LEVEL) && !new RegExp(SOON.source).test(text) && !LIVE.meta && /Meta|Facebook/.test(text) ? `${text} ${soonFor(text)}` : marked;
}

/**
 * BEFORE the LAUNCH button (22 Dec 2026, owner: only Meta lead ads may say "(soon)", and everywhere it is named): a product claim that names Meta lead ads gets its "(soon)" already. The WhatsApp
 * claims keep their pre-launch words ("set up with you in early access") until the button; their levels apply after it.
 */
export function claimBeforeLaunch(key: string, text: string): string {
  if (!PRODUCT_CLAIMS.has(key) || LIVE.meta || new RegExp(SOON.source).test(text)) return text;
  const marked = text.replace(META, (name) => `${name} ${soonFor(text)}`);
  return marked === text && !(key in CLAIM_LEVEL) && /Meta|Facebook/.test(text) ? `${text} ${soonFor(text)}` : marked;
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

/**
 * The WhatsApp level each business type's own WhatsApp claim needs (22 Dec 2026): `"<pack id>": { "<path in landing.json>": level }`. A pack text that is not listed keeps "(soon)" until EVERY level is live
 * (the safe default), so only claims whose proof is named here can clear: an enquiry arriving (receive), drafts a person sends (send), automatic text answers (auto). Not listed on purpose: the lines that promise
 * photos or a brochure sent BY ITSELF when the customer asks (not built: SEND_ON_REQUEST is off) and the schools' fee-reminder templates (their own proof: approved templates sent by a campaign).
 */
export const PACK_CLAIM_LEVEL: Readonly<Record<string, Readonly<Record<string, WhatsappLevel>>>> = {
  textiles: { "meta.title": "receive", "meta.description": "auto" },
  construction_materials: { "meta.title": "send" },
  education: { "steps.1.text": "receive" },
};

/** One text with the markers taken out, when its WhatsApp claim needs only `level` (see PACK_CLAIM_LEVEL). */
export function launchedTextAt(text: string, level: WhatsappLevel | undefined): string {
  if (!level) return launchedText(text);
  const rest = text.replace(SOON, "");
  const set = rest.match(SETTING_UP);
  const body = set ? rest.slice(set[0].length).replace(/^./, (c) => c.toUpperCase()) : rest;
  return markNotLive(body, level);
}

/** Every string of a plain data object (a business type's landing words) with the markers taken out. `levels`: the pack's own claim levels by path (PACK_CLAIM_LEVEL), so "steps.1.text" in any language uses one level. */
export function launchedData<T>(data: T, levels: Readonly<Record<string, WhatsappLevel>> = {}): T {
  const walk = (v: unknown, path: string, level: WhatsappLevel | undefined): unknown => {
    if (typeof v === "string") return launchedTextAt(v, level);
    if (Array.isArray(v)) return v.map((x, i) => walk(x, path ? `${path}.${i}` : String(i), level));
    if (v && typeof v === "object") {
      const o = v as Record<string, unknown>;
      const isText = typeof o.en === "string";
      return Object.fromEntries(Object.entries(o).map(([k, x]) => (isText ? [k, walk(x, path, levels[path] ?? level)] : [k, walk(x, path ? `${path}.${k}` : k, levels[path ? `${path}.${k}` : k] ?? level)])));
    }
    return v;
  };
  return walk(JSON.parse(JSON.stringify(data)), "", undefined) as T;
}
