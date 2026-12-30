// How soon does the address (and with it the loading frame) change on the FIRST tap of a page, with and without a hover before it (job fast-taps, production finding of 31 Dec 2026).
//
//   STAND_IN_DELAY_MS=300 node e2e/visual/first-tap.mjs [--no-build] [--width 1280]
//
// A fresh browser per case: open Today, wait until it is quiet, then press the menu row either at once (a script click has no hover) or after hovering it for 400 ms. Prints ms from the press to the new address.
import { createRequire } from "node:module";
import path from "node:path";

import { PACKS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const WIDTH = Number(arg("width", "1280"));
const BASE = `/app/tenants/${TENANT}`;
const PAGES = ["chats", "calls", "review", "settings"];
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "first-tap", env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1" } });
const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
const rows = [];
try {
  usePack(PACKS[0]);
  for (const name of PAGES) {
    const got = {};
    for (const mode of ["press at once", "hover 400 ms, then press"]) {
      const ctx = await browser.newContext({ viewport: { width: WIDTH, height: 800 }, hasTouch: WIDTH < 800, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
      await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: sessionCookieValue(), url: WEB_URL }]);
      const page = await ctx.newPage();
      await page.goto(`${WEB_URL}${BASE}`, { waitUntil: "domcontentloaded", timeout: 90_000 });
      const sel = WIDTH >= 1100 ? `[data-nav-scroll] a[data-nav-row][href$="/${name}"]` : `a[data-bar-tab][href$="/${name}"]`;
      await page.waitForSelector(sel, { state: "visible", timeout: 60_000 }).catch(() => null);
      await page.waitForLoadState("networkidle", { timeout: 40_000 }).catch(() => null);
      await page.waitForTimeout(1500);
      const row = page.locator(sel).first();
      if (!(await row.count())) {
        got[mode] = null;
        await ctx.close();
        continue;
      }
      await page.evaluate((n) => {
        window.__go = null;
        document.addEventListener("pointerdown", () => {
          const t0 = performance.now();
          const tick = () => (location.pathname.endsWith(`/${n}`) ? (window.__go = performance.now() - t0) : requestAnimationFrame(tick));
          tick();
        }, { capture: true, once: true });
      }, name);
      const box = await row.boundingBox();
      if (mode.startsWith("hover")) {
        if (process.argv.includes("--probe")) {
          const idle = app.trace.length;
          await page.waitForTimeout(3500);
          const quiet = app.trace.slice(idle).filter(([, w]) => !w.includes("/auth/v1/"));
          console.log(`${name}: CONTROL, 3.5 s with no hover: ${quiet.length} API read(s) (${quiet.map(([, w]) => w.replace(/^GET \/v1\/tenants\/[^/]+/, "") || "/").join(", ")})`);
        }
        const before = app.trace.length;
        await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
        await page.waitForTimeout(process.argv.includes("--probe") ? 3500 : 400);
        if (process.argv.includes("--probe")) {
          const reads = app.trace.slice(before).filter(([, w]) => !w.includes("/auth/v1/"));
          console.log(`${name}: the API reads the server made for the hover's prefetch: ${reads.length}${reads.length ? " (" + reads.map(([, w]) => w.replace(/^GET \/v1\/tenants\/[^/]+/, "")).join(", ") + ")" : ""}; auth reads: ${app.trace.slice(before).length - reads.length}`);
        }
      }
      await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
      await page.waitForFunction(() => window.__go !== null, null, { timeout: 30_000 }).catch(() => null);
      got[mode] = await page.evaluate(() => window.__go);
      await ctx.close();
    }
    rows.push({ name, ...got });
  }
} finally {
  await browser.close();
  await app.close();
}
console.log(`width ${WIDTH} px, ${process.env.STAND_IN_DELAY_MS || 0} ms per API read, no CPU or network throttle; ms from the press to the new address`);
for (const r of rows) console.log(`${r.name.padEnd(10)} at once: ${String(Math.round(r["press at once"] ?? -1)).padStart(5)}   after a 400 ms hover: ${String(Math.round(r["hover 400 ms, then press"] ?? -1)).padStart(5)}`);
