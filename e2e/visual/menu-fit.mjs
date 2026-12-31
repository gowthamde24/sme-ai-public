// Does the side menu fit a low laptop screen? Measures, per business type and screen size, whether the menu's own scroll is needed and where Billing and Settings sit (30 Dec 2026).
//   node e2e/visual/menu-fit.mjs [--css FILE] [--out DIR]   (uses the last visual build; VISUAL_CHROME = a Chrome to drive)
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { PACKS, STAGING_FLAGS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const arg = (n) => { const i = process.argv.indexOf(`--${n}`); return i > 0 ? process.argv[i + 1] : null; };
const css = arg("css") ? readFileSync(arg("css"), "utf8") : "";
const OUT = arg("out") ? path.resolve(arg("out")) : null;
if (OUT) mkdirSync(OUT, { recursive: true });
const SIZES = [[1440, 900], [1366, 768], [1280, 720], [1536, 864]];
const { close } = await startApp({ build: false, log: "menu-fit", env: { ...STAGING_FLAGS, DESIGN_V6: "1" } });
try {
  usePack(PACKS[0]);
  await fetch(`${WEB_URL}/app/tenants/${TENANT}`, { headers: { cookie: `sme_consent=1.a0; sb-127-auth-token=${sessionCookieValue()}` }, redirect: "manual", signal: AbortSignal.timeout(240000) }).catch(() => null); // (warm-up: the first page of a fresh server is slow on a busy machine)
  const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
  const cookie = sessionCookieValue();
  const only = arg("only") ? arg("only").split(",") : null;
  const lines = [];
  for (const pack of PACKS.filter((p) => !only || only.includes(p.short))) {
    usePack(pack);
    for (const [w, h] of SIZES) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata", bypassCSP: !!css });
      await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: cookie, url: WEB_URL }]);
      const page = await ctx.newPage();
      await page.goto(`${WEB_URL}/app/tenants/${TENANT}`, { waitUntil: "domcontentloaded", timeout: 120_000 });
      await page.waitForSelector("[data-nav-scroll] a[data-nav-row]", { timeout: 30_000 });
      await page.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => null);
      await page.waitForSelector("a[data-nav-row=v6-billing]", { timeout: 30_000 }).catch(() => null);
      await page.waitForTimeout(2500); // (the business type and the counts arrive after the first paint: the menu must have settled)
      if (css) { await page.addStyleTag({ content: css }); await page.waitForTimeout(300); }
      const m = await page.evaluate(() => {
        const nav = document.querySelector("[data-nav-scroll]");
        const rows = [...document.querySelectorAll("a[data-nav-row]")];
        const by = (id) => rows.find((r) => r.getAttribute("data-nav-row") === id)?.getBoundingClientRect();
        const heights = rows.map((r) => Math.round(r.getBoundingClientRect().height));
        return { scrolls: nav.scrollHeight - nav.clientHeight, navH: nav.clientHeight, billingBottom: by("v6-billing") ? Math.round(by("v6-billing").bottom) : null, settingsBottom: by("v6-settings") ? Math.round(by("v6-settings").bottom) : null, minRow: Math.min(...heights), rows: rows.length, cssMin: rows[0] ? getComputedStyle(rows[0]).minHeight : null, vh: innerHeight };
      });
      console.log(`${pack.short.padEnd(7)} ${w}x${h}`, JSON.stringify(m));
      lines.push(`${pack.short} ${w}x${h} ${JSON.stringify(m)}`);
      if (OUT) writeFileSync(path.join(OUT, "fit.txt"), `${lines.join("\n")}\n`);
      if (OUT) await page.screenshot({ path: path.join(OUT, `${pack.short}-${w}x${h}.png`) });
      await ctx.close();
    }
  }
  await browser.close();
} finally {
  await close();
}
