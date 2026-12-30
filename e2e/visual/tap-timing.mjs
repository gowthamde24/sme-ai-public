// How long a tap on a menu row takes to answer (job fast-taps, 30 Dec 2026), on a phone (390 x 844) with a slow processor and a slow 4G line, on the visual tests' invented backend.
//
//   STAND_IN_DELAY_MS=120 node e2e/visual/tap-timing.mjs [--no-build] [--runs 3] [--only calls,chats]
//
// For each page it opens Today, opens the More sheet, taps the row, and writes down (ms after the tap): when the tapped row is marked current, when a frame (the skeleton) is on screen, and when the page's own content is there (the frame gone).
// STAND_IN_DELAY_MS stands for the round trip to the real API (production: one read 60-330 ms): without it the invented backend answers at once and a waiting read shows nothing. Prints a table; exit code 0.
import { createRequire } from "node:module";
import path from "node:path";

import { TENANT, WEB_DIR, WEB_URL, PACKS, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
// TAP_PRODUCTION=1: the flags the production web has on for Today and the menu (deploy/settings/production/web.env): the one-request bootstrap and Today summary (the stand-in answers both), the per-request read memo, and the screens that add reads
const PRODUCTION_FLAGS = { BOOTSTRAP: "1", TODAY_SUMMARY_SCREENS: "1", REQUEST_MEMO: "1", TODAY_OPEN: "1", TASK_SCREENS: "1", OUTREACH_SCREENS: "1", LEADS_SCREENS: "1" };
const RUNS = Number(arg("runs", "3"));
const ONLY = arg("only", "")?.split(",").filter(Boolean);
const BASE = `/app/tenants/${TENANT}`;
// the pages of the invented backend's menu with the v6 flags; TAP_PAGES=a,b picks others (the id of the business's own page: its workspace id is Today)
const PAGES = process.env.TAP_PAGES ? process.env.TAP_PAGES.split(",") : ["review", "chats", "calls", "lead-desk", "visits", "report", "phone-number", "settings", "billing", "my-assistant", "call-list", "followups", "quotes"].filter((p) => !ONLY.length || ONLY.includes(p));
const median = (xs) => (xs.length ? [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)] : null);

const app = await startApp({ build: !process.argv.includes("--no-build"), log: "tap-timing", env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1", ...(process.env.TAP_PRODUCTION ? PRODUCTION_FLAGS : {}) } });
const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
const cookie = sessionCookieValue();
usePack(PACKS[0]);
const rows = [];
try {
  for (const name of PAGES) {
    const got = { current: [], frame: [], done: [] };
    for (let run = 0; run < RUNS; run++) {
      const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
      await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: cookie, url: WEB_URL }]);
      const page = await ctx.newPage();
      const prefetches = [];
      page.on("response", async (r) => {
        if (r.request().headers()["next-router-prefetch"]) prefetches.push({ url: new URL(r.url()).pathname.split("/").pop(), bytes: (await r.body().catch(() => Buffer.alloc(0))).length });
      });
      const traced = app.trace.length;
      await page.goto(`${WEB_URL}${BASE}${name === TENANT ? "/visits" : ""}`, { waitUntil: "domcontentloaded", timeout: 90_000 });
      await page.waitForSelector('[data-bar-tab="more"]', { timeout: 60_000 });
      await page.waitForLoadState("networkidle", { timeout: 30_000 }).catch(() => null);
      // a row of the phone's bottom bar is tapped where it is; any other opens through More
      if (run === 0 && !got.pf) got.pf = `${prefetches.length} prefetch request(s) on the load of Today, ${prefetches.reduce((a, p) => a + p.bytes, 0)} B; stand-in reads in that load: ${app.trace.length - traced}`;
      let link = page.locator(`a[data-bar-tab][href$="/${name}"]`).first();
      if (!(await link.count())) {
        await page.locator('[data-bar-tab="more"]').tap({ timeout: 15_000 });
        await page.waitForSelector("[data-more-sheet]", { timeout: 15_000 });
        link = page.locator(`[data-more-sheet] a[data-nav-row][href$="/${name}"]`).first();
      }
      if (!(await link.count())) {
        console.log(`${name}: no row in the sheet; rows: ${(await page.$$eval("a[data-nav-row]", (as) => as.map((a) => new URL(a.href).pathname.split("/").pop()))).join(",")}`);
        await ctx.close();
        break;
      }
      await link.scrollIntoViewIfNeeded();
      const cdp = await ctx.newCDPSession(page);
      await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
      await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: (1.6 * 1024 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 });
      await page.evaluate((nm) => {
        const w = window;
        w.__t = { t0: 0, current: null, frame: null, done: null };
        const sel = `a[data-nav-row][href$="/${nm}"], a[data-bar-tab][href$="/${nm}"]`;
        document.addEventListener("pointerdown", () => (w.__t.t0 = performance.now()), { capture: true, once: true });
        const check = () => {
          if (!w.__t.t0) return;
          const now = performance.now() - w.__t.t0;
          const row = document.querySelector(sel);
          if (w.__t.current === null && (row?.getAttribute("aria-current") === "page" || row?.hasAttribute("data-tapped"))) w.__t.current = now;
          if (w.__t.frame === null && document.querySelector("[data-skeleton]")) w.__t.frame = now;
          if (w.__t.done === null && location.pathname.endsWith(`/${nm}`) && !document.querySelector("[data-skeleton]") && document.querySelector("main")) w.__t.done = now;
        };
        new MutationObserver(check).observe(document, { subtree: true, childList: true, attributes: true });
        const tick = () => (check(), requestAnimationFrame(tick));
        requestAnimationFrame(tick);
      }, name);
      const before = app.trace.length;
      const tTap = Date.now();
      await link.tap();
      await page.waitForFunction(() => window.__t.done !== null, null, { timeout: 60_000 }).catch(() => null);
      const t = await page.evaluate(() => window.__t);
      if (process.env.TAP_TRACE && run === 0) {
        await page.waitForTimeout(Number(process.env.TAP_TRACE_MS || 2500)); // (the parts that stream later ask for their reads after the page is drawn)
        console.log(`-- ${name}: API reads of the server after the tap (ms after the tap; the stand-in answers after STAND_IN_DELAY_MS)`);
        for (const [at, what] of app.trace.slice(before)) console.log(`   ${String(at - tTap).padStart(5)}  ${what.replace(/[0-9a-f]{8}-[0-9a-f-]{27}/g, "<id>")}`);
      }
      for (const k of ["current", "frame", "done"]) if (t[k] !== null) got[k].push(t[k]);
      await ctx.close();
    }
    rows.push({ page: name, current: median(got.current), frame: median(got.frame), done: median(got.done), pf: got.pf });
  }
} finally {
  await browser.close();
  await app.close();
}
const f = (n) => (n === null ? "  -  " : String(Math.round(n)).padStart(5));
console.log(`delay per API read: ${process.env.STAND_IN_DELAY_MS || 0} ms; phone 390 px, CPU x4, 4G 1.6 Mbit/150 ms; median of ${RUNS}`);
console.log("page            row current  frame shown  content shown   (ms after the tap)");
for (const r of rows) console.log(`${r.page.padEnd(15)} ${f(r.current)}        ${f(r.frame)}        ${f(r.done)}`);
console.log(rows[0]?.pf ?? "");
