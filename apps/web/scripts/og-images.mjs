// npm run og:images (job BS, extended by job CM): draws the share pictures (1200 x 630, Open Graph and Twitter) with a real browser: the logo, the headline and the product name.
//   public/og/og-<lang>.png            (5)  the home page and the fixed pages (en / te / hi / kn: the orb layout, with scripts/og-home-art.png on the right; ta: as the others)
//   public/og/og-<slug>-<lang>.png     (15) one business type's page, in that type's colour
// The words are the pages' own (i18n/strings/site.json v9.hero.3 (the home page's headline) / hero.eyebrow, and each business type's landing hero in lib/site/site-packs.generated.json, which `make site-packs` builds), so a picture never says what the page
// does not. The generated files are committed; run this when a headline, the circle or a colour changes. A test (lib/seo/seo.test.ts) checks every file exists at 1200 x 630.
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.resolve(here, "..");
const require = createRequire(process.env.PLAYWRIGHT_PACKAGE_JSON ?? path.resolve(web, "../../e2e/package.json")); // (PLAYWRIGHT_PACKAGE_JSON: the package.json of any checkout that has playwright installed)
const { chromium } = require("playwright");

const site = JSON.parse(readFileSync(path.join(web, "i18n/strings/site.json"), "utf8"));
const packs = JSON.parse(readFileSync(path.join(web, "lib/site/site-packs.generated.json"), "utf8")).packs;
const held = new Set(JSON.parse(readFileSync(path.join(web, "lib/site/held-pack-words.json"), "utf8")).english);
// a line nobody has read yet is drawn in English, as the page shows it (i18n/strings/index.ts, lib/site/packs.ts)
const words = (entry, lang) => (entry.until_read && lang !== "ta" && entry.status?.[lang] !== "reviewed") || held.has(entry.en) ? entry.en : (entry[lang] ?? entry.en);
const brand = /BRAND_NAME = "([^"]+)"/.exec(readFileSync(path.join(web, "design/brand.ts"), "utf8"))[1].split(" ")[0];
const assistant = /DEFAULT_ASSISTANT_NAME = "([^"]+)"/.exec(readFileSync(path.join(web, "lib/assistant/name.ts"), "utf8"))[1]; // {assistant} in a headline is the default name here (the public site never has a workspace's own)
const mark = `data:image/svg+xml;base64,${readFileSync(path.join(web, "public/icons/mark.svg")).toString("base64")}`;
// the orb and its rings, no words: cut from the home picture made on 19 Nov (that layout was never in this script)
const homeArt = `data:image/png;base64,${readFileSync(path.join(here, "og-home-art.png")).toString("base64")}`;
const out = path.join(web, "public/og");
mkdirSync(out, { recursive: true });

// the accent tokens of design/tokens.css (--v2-pack-*-edge / -text), light theme
const ACCENT = { rose_silk: { edge: "#be3455", text: "#9f1d3d" }, terracotta: { edge: "#b4532a", text: "#8f3c14" }, sky_blue: { edge: "#2f7db5", text: "#14527f" } };
const HOME = { edge: "#c2410c", text: "#c2410c" };
const clean = (s) => s.replaceAll("{assistant}", assistant).replaceAll("⁠", "").replaceAll("&", "&amp;").replaceAll("<", "&lt;");
const fonts = { en: "system-ui, sans-serif", te: "'Noto Sans Telugu', 'Telugu MN', system-ui, sans-serif", hi: "'Noto Sans Devanagari', 'Devanagari Sangam MN', system-ui, sans-serif", kn: "'Noto Sans Kannada', 'Kannada Sangam MN', system-ui, sans-serif", ta: "'Noto Sans Tamil', 'Tamil Sangam MN', system-ui, sans-serif" };

const jobs = [];
// `npm run og:images -- ta` draws only the languages named after it (the other files stay byte for byte as they are)
const only = process.argv.slice(2);
for (const lang of ["en", "te", "hi", "kn", "ta"].filter((l) => only.length === 0 || only.includes(l))) {
  jobs.push({ file: `og-${lang}.png`, lang, eyebrow: site["hero.eyebrow"][lang] ?? site["hero.eyebrow"].en, h1: words(site["v9.hero.3"], lang), english: site["v9.hero.3"].en, colour: HOME, orb: lang !== "ta" });
  for (const p of packs) jobs.push({ file: `og-${p.slug}-${lang}.png`, lang, eyebrow: p.hero.eyebrow[lang] ?? p.hero.eyebrow.en, h1: words(p.hero.h1, lang), english: p.hero.h1.en, colour: ACCENT[p.accent] ?? HOME });
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
for (const { file, lang, eyebrow, h1, english, colour, orb } of jobs) {
  const h1Font = h1 === english ? fonts.en : fonts[lang]; // (a held headline is English: an Indian-language font would draw its letters in another face)
  const size = lang === "ta" ? 38 : h1.length > 60 ? (h1 === english ? 50 : 44) : h1 === english ? 58 : 50; // (Tamil is wider: 38 keeps "follow-up" on one line)
  await page.setContent(orb ? `<!doctype html><html lang="${lang}"><body style="margin:0;width:1200px;height:630px;background:#fafafa;font-family:${fonts[lang]};color:#17161c;position:relative;overflow:hidden">
<img src="${homeArt}" width="500" height="630" alt="" style="position:absolute;left:700px;top:0;-webkit-mask-image:radial-gradient(circle at 282px 285px,#000 224px,transparent 282px)">
<div style="position:absolute;left:72px;top:0;height:630px;width:640px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start">
<p style="margin:0;padding:0 20px;font-size:24px;line-height:44px;border-radius:22px;background:#ffe8d8;font-weight:700;color:#b43a0a;white-space:nowrap">${clean(eyebrow)}</p>
<h1 style="margin:28px 0 0;font-family:${h1Font};font-size:${h1 === english ? 62 : 52}px;line-height:1.16;font-weight:800;letter-spacing:-1px">${clean(h1).replace(/\S+-\S+/g, '<span style="white-space:nowrap">$&</span>')}</h1>
<p style="margin:40px 0 0;display:flex;align-items:center;gap:18px;font-family:${fonts.en};font-size:36px;font-weight:700"><img src="${mark}" width="40" height="40" alt="">${brand}</p>
</div></body></html>` : `<!doctype html><html lang="${lang}"><body style="margin:0;width:1200px;height:630px;background:#f9f8f6;font-family:${fonts[lang]};color:#17161c;display:grid;grid-template-columns:420px 1fr;align-items:center;position:relative;overflow:hidden">
<div style="position:absolute;left:0;top:0;bottom:0;width:420px;background:${colour.edge}"></div>
<div style="position:relative;display:grid;place-items:center;height:630px"><div style="width:300px;height:300px;border-radius:72px;background:#f9f8f6;display:grid;place-items:center;box-shadow:0 20px 40px rgba(0,0,0,.25)"><img src="${mark}" width="220" height="220" alt="" style="display:block"></div></div>
<div style="padding:0 64px 0 56px">
<p style="margin:0 0 18px;font-size:28px;font-weight:600;color:${colour.text}">${clean(eyebrow)}</p>
<h1 style="margin:0;font-family:${h1Font};font-size:${size}px;line-height:1.22;font-weight:800;letter-spacing:-0.5px">${clean(h1)}</h1>
<p style="margin:32px 0 0;font-family:${fonts.en};font-size:34px;font-weight:700;color:#17161c"><span style="color:${colour.edge}">●</span> ${brand}</p>
</div></body></html>`);
  await page.screenshot({ path: path.join(out, file) });
  console.log(file);
}
await browser.close();
