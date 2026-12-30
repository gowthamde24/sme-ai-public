// Two pictures of the owner's findings of 31 Dec 2026 (made-up data, the visual tests' stand-in): the waiting reply with "Don't send", and the Add photos panel opened on its items with "Add 2 photos".
//
//   node e2e/visual/chat-owner-shots.mjs [--no-build] [--out DIR]   (390 px wide phone, then 1280 px desktop)
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { LEAD } from "./fixtures.mjs";
import { PACKS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const OUT = path.resolve(arg("out", "/Volumes/Stack19/stack19/v2-overnight/shots-chat-owner"));
mkdirSync(OUT, { recursive: true });
const CHAT = `/app/tenants/${TENANT}/chats/${LEAD}`;
const T = `^/v1/tenants/${TENANT}`;
const json = (body) => (_req, res) => {
  res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify(body));
};
// the waiting reply of the fixtures belongs to the lead LEAD (Anita Textiles): one chat for it, made up here
const ANITA = { lead_id: LEAD, name: "Anita Textiles", display_name: "Anita Textiles", company: null, last_at: "2026-10-14T04:40:00Z", last_direction: "in", preview: "What is the price of the red saree?", unread: true, window_open: true, window_expires_at: null, stopped: false, handled_by: "none", channel: "whatsapp" };
const routes = [
  ["GET", new RegExp(`${T}/conversations$`), json({ conversations: [ANITA], next_before: null })],
  ["GET", new RegExp(`${T}/conversations/${LEAD}$`), json({ ...ANITA, whatsapp_consent: "granted", next_before: null, customer_check: "yes", items: [{ direction: "in", id: "bbbbbbbb-bbbb-4bbb-8bbb-000000000201", at: "2026-10-14T04:40:00Z", text: "What is the price of the red saree?" }] })],
];
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "chat-owner-shots", routes, env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1" } });
const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
const fails = [];
try {
  usePack(PACKS[0]);
  for (const [label, viewport] of [["phone", { width: 390, height: 844 }], ["desktop", { width: 1280, height: 800 }]]) {
    const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
    await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: sessionCookieValue(), url: WEB_URL }]);
    const page = await ctx.newPage();
    await page.goto(`${WEB_URL}${CHAT}`, { waitUntil: "domcontentloaded", timeout: 90_000 });
    const card = page.locator('[data-part="reply-ready"]');
    await card.waitFor({ state: "visible", timeout: 60_000 });
    await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => null);
    await page.evaluate(() => { const c = document.querySelector('[data-part="chat-column"]'); if (c) c.scrollTop = c.scrollHeight; }); // (as the chat itself follows its newest message)
    await page.waitForTimeout(300);
    if (process.env.SHOTS_DEBUG_LAYOUT) {
      console.log(label, JSON.stringify(await card.evaluate((e) => {
        const out = [];
        const r = e.getBoundingClientRect();
        out.push({ self: [Math.round(r.top), Math.round(r.bottom)], vh: innerHeight });
        for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) {
          const cs = getComputedStyle(n);
          const b = n.getBoundingClientRect();
          if (/(auto|scroll|hidden|clip)/.test(cs.overflowY) || n.scrollHeight > n.clientHeight + 1) out.push({ tag: n.tagName, part: n.getAttribute("data-part"), overflowY: cs.overflowY, rect: [Math.round(b.top), Math.round(b.bottom)], scrollTop: Math.round(n.scrollTop), scrollH: n.scrollHeight, clientH: n.clientHeight });
        }
        return out;
      })));
    }
    const names = await card.getByRole("button").allTextContents();
    if (!names.includes("Don't send")) fails.push(`${label}: no "Don't send" among ${JSON.stringify(names)}`);
    await page.screenshot({ path: path.join(OUT, `1-waiting-reply-${label}.png`) });
    // Add photos: opens on the items at once
    await page.locator('[data-part="add-photos-open"]').scrollIntoViewIfNeeded();
    await page.locator('[data-part="add-photos-open"]').click();
    await page.locator('[data-part="photos-items"] input[type="checkbox"]').first().waitFor({ state: "visible", timeout: 15_000 }).catch(() => fails.push(`${label}: the items did not show at once`));
    const boxes = page.locator('[data-part="photos-items"] input[type="checkbox"]');
    const closeFirst = await page.locator('[data-part="add-photos-panel"] button').last().textContent();
    if (closeFirst?.trim() !== "Close") fails.push(`${label}: the closing button says "${closeFirst}" with nothing picked`);
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    const closeThen = await page.locator('[data-part="add-photos-panel"] button').last().textContent();
    if (closeThen?.trim() !== "Add 2 photos") fails.push(`${label}: the closing button says "${closeThen}" with two picked`);
    await page.locator('[data-part="add-photos-panel"]').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(OUT, `2-add-photos-${label}.png`) });
    // (pressing "Don't send" is covered by the unit tests: the stand-in backend only looks, it refuses a decline)
    await ctx.close();
  }
} finally {
  await browser.close();
  await app.close();
}
console.log(fails.length ? `FAILED:\n- ${fails.join("\n- ")}` : `CHAT OWNER SHOTS OK (pictures in ${OUT})`);
process.exit(fails.length ? 1 : 0);
