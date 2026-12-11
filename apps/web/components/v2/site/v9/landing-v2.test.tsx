// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { siteT } from "@/i18n/site";
import picks from "@/lib/site/landing-picks.json";
import counts from "@/lib/site/sample-voice-counts.json";

import { V9Hero } from "./generated";
import { StickyBar } from "./sticky";
import { V9Chose, V9Dev, V9Picker, V9Why, V9Works } from "./v2";

const LANGS = ["en", "te", "hi", "kn", "ta"] as const;
const html = (node: React.ReactElement) => renderToStaticMarkup(node);

describe("landing v2 (planner and owner's yes, 9 Dec 2026)", () => {
  it("the hero says the new headline in every language and offers Hear a call only where there is something to play", () => {
    for (const lang of LANGS) {
      const t = siteT(lang);
      const withHear = html(<V9Hero t={t} lang={lang} hear="#sample-calls" />);
      expect(withHear, lang).toContain('data-part="hear-a-call"');
      expect(withHear, lang).toContain(t("v9.v2.hear"));
      expect(html(<V9Hero t={t} lang={lang} />), lang).not.toContain("hear-a-call");
    }
    expect(html(<V9Hero t={siteT("en")} lang="en" />)).toContain("Every call answered. Every lead followed up.");
  });
  it("the hero speaks to any business, not only a shop; the proof line keeps the real silk saree shop (10 Dec 2026)", () => {
    for (const lang of LANGS) {
      const t = siteT(lang);
      expect(t("v9.hero.3"), lang).not.toMatch(/\bshop\b|दुकान|అంగడి|షాప్|ಅಂಗಡಿ|கடை/);
      expect(t("v9.hero.4"), lang).not.toMatch(/\bshops\b|दुकानों|షాప్‌లతో|ಅಂಗಡಿಗಳ|கடைகளுடன்/);
    }
    expect(siteT("en")("v9.v2.proof.1")).toBe("Built with a real silk saree shop.");
  });
  it("picking a business shows right there what the assistant does for it, with links to its page and example call; the first is chosen to start with (owner, 11 Dec 2026)", () => {
    const en = html(<V9Picker t={siteT("en")} lang="en" />);
    expect([...en.matchAll(/name="v2-pick"/g)]).toHaveLength(picks.slugs.length);
    expect([...en.matchAll(/checked=""/g)]).toHaveLength(1);
    expect([...en.matchAll(/class="v2-pick-panel" data-i="(\d)"/g)].map((m) => Number(m[1]))).toEqual(picks.slugs.map((_, i) => i));
    expect(en).toContain('href="/for/textiles#example-call"');
    for (const panel of en.split('class="v2-pick-panel"').slice(1)) {
      const sentences = panel.match(/<p lang="en">([^<]*)<\/p>/)![1].split(/[.?!](?:\s|$)/).filter(Boolean);
      expect(sentences.length, panel.slice(0, 120)).toBeGreaterThanOrEqual(3);
      expect(sentences.length, panel.slice(0, 120)).toBeLessThanOrEqual(5);
    }
  });
  it("the picker is data: each panel opens that business's page, in the visitor's language; Tamil gets the English pages", () => {
    const en = html(<V9Picker t={siteT("en")} lang="en" />);
    expect([...en.matchAll(/data-pick="([a-z-]+)"/g)].map((m) => m[1])).toEqual(picks.slugs);
    expect(en).toContain('href="/for/textiles"');
    expect(html(<V9Picker t={siteT("te")} lang="te" />)).toContain('href="/te/for/clinics"');
    expect(html(<V9Picker t={siteT("ta")} lang="ta" />)).toContain('href="/for/clinics"');
  });
  it("says nothing it cannot back: calls and WhatsApp are 'set up with you', no data-location claim, no customer count, no 'answered today'", () => {
    for (const lang of LANGS) {
      const t = siteT(lang);
      const text = [html(<V9Why t={t} />), html(<V9Works t={t} />), html(<V9Dev t={t} lang={lang} />), html(<V9Hero t={t} lang={lang} hear="#x" />)].join(" ");
      expect(text, lang).not.toMatch(/stays in India|Mumbai|are answered by the assistant today/i);
      expect(text, lang).not.toMatch(/\b\d[\d,]* (shops|businesses|customers)\b/i);
    }
    const why = html(<V9Why t={siteT("en")} />);
    expect(why).toContain("set up with you in early access");
    expect(why).toContain("GST shown on every bill");
    expect(why).not.toContain("GST on every bill");
  });
  it("one hub: each tool is named once, with the way it really goes; the developers line and the developers strip", () => {
    const works = html(<V9Works t={siteT("en")} />);
    const ways = Object.fromEntries([...works.matchAll(/<li data-tool="([\w-]+)" data-way="(in|out|both)"/g)].map((m) => [m[1], m[2]]));
    expect(ways).toEqual({ form: "in", uploads: "in", facebook: "in", whatsapp: "both", today: "out", sheets: "both", zoho: "both", hubspot: "both" });
    for (const name of ["Website forms", "Uploaded lists", "Facebook leads", "WhatsApp", "Today screen", "Google Sheets", "Zoho", "HubSpot"]) expect(works.split(`>${name}<`).length - 1, name).toBe(1);
    // a moving dot for each way a line goes, and none on the one that is not open yet; every dot is already under way (a negative begin), so none sits at the drawing's corner
    const dots = [...works.matchAll(/data-dot="([\w-]+)" data-dot-way="(in|out)"/g)].map((m) => `${m[1]}:${m[2]}`).sort();
    expect(dots).toEqual(["form:in", "hubspot:in", "hubspot:out", "sheets:in", "sheets:out", "today:out", "uploads:in", "whatsapp:in", "whatsapp:out", "zoho:in", "zoho:out"]);
    expect([...works.matchAll(/begin="([^"]*)"/g)].every((m) => m[1].startsWith("-"))).toBe(true);
    expect(works.match(/\(set up with you\)/g)).toHaveLength(1);
    expect(works.match(/\(soon\)/g)).toHaveLength(1); // (lead ads are not open yet: the help page says so)
    expect(works).toContain("Zapier, Make or n8n");
    expect(works).toContain("Not on this list? Tell us.");
    expect(html(<V9Dev t={siteT("en")} lang="en" />)).toContain('href="/for/developers"');
    expect(html(<V9Dev t={siteT("kn")} lang="kn" />)).toContain('href="/kn/for/developers"');
    expect(html(<V9Dev t={siteT("ta")} lang="ta" />)).toContain('href="/for/developers"'); // no Tamil guide: the English page
  });
  it("how the voices were chosen is shown in counted figures and one dot for each voice tried (owner, 11 Dec 2026)", () => {
    const en = html(<V9Chose t={siteT("en")} />);
    expect(en).toContain(">48+<"); // the grids below show 48 or more for every Indian language
    for (const s of ["2,500+", "test recordings", "voices tried per Indian language", "languages, reviewed with native speakers", "checked as a caller hears"]) expect(en, s).toContain(s);
    expect(en).not.toMatch(/every one|A real call can sound different|studio|laboratory|certified/i);
    const grids = en.split('class="dots9-grid"').slice(1).map((g) => g.split("</div>")[0]);
    expect(grids.map((g) => [(g.match(/<i[ >]/g) ?? []).length, (g.match(/class="on d\d+"/g) ?? []).length])).toEqual(counts.languages.map((l) => [l.tried, l.used]));
    expect(counts.languages.map((l) => l.code)).toEqual(["te", "hi", "kn", "en"]);
    // "48 per Indian language" is a floor: no Indian language has fewer
    expect(Math.min(...counts.languages.filter((l) => l.code !== "en").map((l) => l.tried))).toBeGreaterThanOrEqual(counts.headline);
    expect(en).toContain('data-reveal=""');
    for (const lang of LANGS) expect(html(<V9Chose t={siteT(lang)} />), lang).toContain("2,500+");
  });
  it("no sample-call line says the sample voices can be chosen in the app: the app does not list some of them for that language (planner, 11 Dec 2026)", () => {
    const t = siteT("en");
    expect(t("v9.smp.h")).toBe("Hear sample calls in your language");
    for (const key of ["v9.smp.h", "v9.smp.fun", "v9.smp.voices", "v9.smp.voices.tuned"] as const) expect(t(key), key).not.toMatch(/you can choose/i);
  });
  it("the bar on a phone: hidden to start with (not in the tab order), the two buttons", () => {
    const bar = html(<StickyBar hear="#sample-calls" join="#early-access" hearLabel="Hear a call" joinLabel="Join" />);
    expect(bar).toContain('aria-hidden="true"');
    expect(bar).toContain('href="#sample-calls"');
    expect(bar).toContain('href="#early-access"');
    expect(html(<StickyBar hear={null} join="#early-access" hearLabel="Hear a call" joinLabel="Join" />)).not.toContain("Hear a call");
  });
});
