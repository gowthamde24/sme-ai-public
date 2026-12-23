// @vitest-environment node
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { LANGS } from "@/i18n/lang";

import { COOKIE_FACTS } from "./cookies";
import { legalDocument, type DocId } from "./documents";

/**
 * 23 Dec 2026: what a visitor or a shop reads says what KIND of partner handles data, never our supplier's name. Meta and Google stay (a customer connects their own account there), and so do the CRMs a customer connects:
 * "Zoho" is one of them, so it is refused only in the legal texts, where it would be our mail provider. The names are kept for us in services/ai-api/app/dpdp/data/subprocessors.json.
 */
const LATIN = /voicelink|plivo|sarvam|cartesia|anthropic|\bclaude\b|supabase|google cloud|\bresend\b(?=[.,;)]| (is|sends|in)\b)/i;
const SCRIPTS = /ವಾಯ್ಸ್\u200c?ಲಿಂಕ್|ಕಾರ್ಟೇ|ಸರ್ವಮ್|ಆಂಥ್ರೊ|ಸುಪಾಬೇಸ್|ಗೂಗಲ್ ಕ್ಲೌಡ್|వాయిస్\u200c?లింక్|కార్టే|ఆంత్రో|సుపాబేస్|గూగుల్ క్లౌడ్|वॉइस\u200c?लिंक|कार्टे|एंथ्रो|सुपाबेस|गूगल क्लाउड/;
/**
 * The one exception (owner, 23 Dec 2026): the footer row of the website shows the logo of the voice company, because that company asked us to mention its name there. This key is the logo's label and may hold the bare name, nothing more
 * (the row's other files: components/v2/site/SupportedBy.tsx and v9/generated.tsx).
 */
const FOOTER_LOGO = { file: "site.json", key: "v9.ftr.30", values: ["Cartesia", "ಕಾರ್ಟೇಶಿಯಾ"] };
const STRINGS = join(__dirname, "../../i18n/strings");

describe("no public text names a supplier of ours", () => {
  it.each(["privacy", "terms", "data-deletion", "aup"] as DocId[])("%s, in every language", (id) => {
    for (const lang of LANGS) {
      const text = JSON.stringify(legalDocument(id, lang).doc);
      for (const re of [LATIN, SCRIPTS, /\bzoho\b/i]) expect(text.match(re)?.[0], `${id}:${lang}`).toBeUndefined();
    }
    expect(JSON.stringify(COOKIE_FACTS)).not.toMatch(LATIN);
  });
  it("the words of the website and the app (every dictionary, every language)", () => {
    const files = readdirSync(STRINGS).filter((f) => f.endsWith(".json"));
    expect(files).toEqual(expect.arrayContaining(["app.json", "legal.json", "site.json", "signup.json"]));
    for (const f of files) {
      const dict = JSON.parse(readFileSync(join(STRINGS, f), "utf8")) as Record<string, Record<string, unknown>>;
      for (const [key, entry] of Object.entries(dict)) for (const [lang, v] of Object.entries(entry)) if (typeof v === "string" && !(f === FOOTER_LOGO.file && key === FOOTER_LOGO.key && FOOTER_LOGO.values.includes(v))) for (const re of [LATIN, SCRIPTS]) expect(v.match(re)?.[0], `${f}:${key}:${lang}`).toBeUndefined();
    }
  });
});
