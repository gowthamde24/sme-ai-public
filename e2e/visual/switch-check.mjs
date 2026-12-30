// Opening and switching chats stays inside the page (job fast-taps, review of 93ceb3806): no frame (skeleton) appears, the list keeps its scroll, the row that was pressed keeps the focus.
//
//   node e2e/visual/switch-check.mjs [--no-build]      exit code 1 when a check fails
//
// On the visual tests' invented backend, at 1280 x 800: Conversations, scroll the list, open the first chat, the second, the first again; a MutationObserver writes down every skeleton that is drawn.
import { createRequire } from "node:module";
import path from "node:path";

import { PACKS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const BASE = `/app/tenants/${TENANT}`;
const fails = [];
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "switch-check", env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1" } });
const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
try {
  usePack(PACKS[0]);
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
  await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: sessionCookieValue(), url: WEB_URL }]);
  const page = await ctx.newPage();
  await page.goto(`${WEB_URL}${BASE}/chats`, { waitUntil: "domcontentloaded", timeout: 90_000 });
  await page.waitForSelector('[data-part="chat-list"] a', { timeout: 60_000 });
  await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => null);
  const rows = page.locator('[data-part="chat-list"] a');
  const n = await rows.count();
  if (n < 2) fails.push(`only ${n} chat row(s) in the list: cannot switch`);
  await page.evaluate(() => {
    window.__sk = 0;
    new MutationObserver((ms) => {
      for (const m of ms) for (const el of m.addedNodes) if (el instanceof Element && (el.matches("[data-skeleton]") || el.querySelector("[data-skeleton]"))) window.__sk++;
    }).observe(document, { subtree: true, childList: true });
    const ul = document.querySelector('[data-part="chat-list"]');
    if (ul) ul.scrollTop = 40;
  });
  const scrollable = await page.evaluate(() => { const ul = document.querySelector('[data-part="chat-list"]'); return ul ? ul.scrollHeight > ul.clientHeight : false; });
  const topBefore = await page.evaluate(() => document.querySelector('[data-part="chat-list"]')?.scrollTop ?? -1);
  for (const i of [0, 1, 0]) {
    await rows.nth(i).click();
    await page.waitForFunction((k) => document.querySelectorAll('[data-part="chat-list"] a')[k]?.getAttribute("aria-current") === "true", i, { timeout: 30_000 });
    await page.waitForTimeout(600);
    const st = await page.evaluate(() => ({ sk: window.__sk, top: document.querySelector('[data-part="chat-list"]')?.scrollTop ?? -1, y: window.scrollY, inList: !!document.querySelector('[data-part="chat-list"]') }));
    if (st.sk > 0) fails.push(`chat ${i + 1}: a skeleton was drawn (${st.sk}x)`);
    if (!st.inList) fails.push(`chat ${i + 1}: the list is gone`);
    if (scrollable && st.top !== topBefore) fails.push(`chat ${i + 1}: the list's scroll moved (${topBefore} -> ${st.top})`);
  }
  console.log(`rows ${n}, list scrollable: ${scrollable}, skeleton draws: ${await page.evaluate(() => window.__sk)}`);
} finally {
  await browser.close();
  await app.close();
}
console.log(fails.length ? `FAILED:\n- ${fails.join("\n- ")}` : "SWITCH CHECK PASSED");
process.exit(fails.length ? 1 : 0);
