// The v6 side menu and the phone's More sheet for the business types that have pages of their own (30 Dec 2026), on the visual tests' invented backend, with DESIGN_V6 on.
//   node e2e/visual/type-menu-shots.mjs [--out DIR]     (uses the last visual build; VISUAL_CHROME = a Chrome to drive)
import { mkdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { PACKS, STAGING_FLAGS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const i = process.argv.indexOf("--out");
const OUT = path.resolve(i > 0 ? process.argv[i + 1] : "type-menu-out");
mkdirSync(OUT, { recursive: true });
const BASE = `/app/tenants/${TENANT}`;
const norm = (s) => (s ?? "").replace(/\s+/g, " ").trim();

const { standIn, close } = await startApp({ build: false, log: "type-menu", env: { ...STAGING_FLAGS, DESIGN_V6: "1" } });
const summary = {};
try {
  const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
  const cookie = sessionCookieValue();
  const make = async (viewport) => {
    const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
    await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: cookie, url: WEB_URL }]);
    return ctx;
  };
  for (const pack of PACKS) {
    usePack(pack);
    const lap = await (await make({ width: 1440, height: 900 })).newPage();
    await lap.goto(`${WEB_URL}${BASE}`, { waitUntil: "domcontentloaded", timeout: 60_000 });
    await lap.waitForSelector("[data-nav-scroll] a[data-nav-row]", { timeout: 30_000 });
    await lap.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => null);
    await lap.waitForTimeout(1000);
    summary[pack.short] = await lap.evaluate(() => [...document.querySelectorAll("[data-nav-group]")].map((g) => ({ group: g.getAttribute("aria-label"), rows: [...g.querySelectorAll("a[data-nav-row]")].map((a) => ({ id: a.getAttribute("data-nav-row"), text: (a.textContent ?? "").replace(/\s+/g, " ").trim(), href: new URL(a.href).pathname.replace(/^.*\/tenants\/[^/]+/, "") })) })));
    await lap.screenshot({ path: path.join(OUT, `${pack.short}-laptop.png`) });
    await lap.context().close();
    const ph = await (await make({ width: 390, height: 844 })).newPage();
    await ph.goto(`${WEB_URL}${BASE}`, { waitUntil: "domcontentloaded", timeout: 60_000 });
    await ph.waitForSelector("[data-bar-tab]", { timeout: 30_000 });
    await ph.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => null);
    await ph.click('[data-bar-tab="more"]');
    await ph.waitForSelector("[data-more-sheet]");
    await ph.waitForTimeout(600);
    summary[`${pack.short}-phone-more`] = await ph.evaluate(() => [...document.querySelectorAll("[data-more-sheet] a[data-nav-row]")].map((a) => (a.textContent ?? "").replace(/\s+/g, " ").trim()));
    await ph.screenshot({ path: path.join(OUT, `${pack.short}-phone-more.png`) });
    await ph.context().close();
  }
  await browser.close();
} finally {
  await close();
}
writeFileSync(path.join(OUT, "menus.json"), JSON.stringify(summary, null, 1));
console.log(JSON.stringify(summary, null, 1));
