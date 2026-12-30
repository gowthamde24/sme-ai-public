// Opening, closing and switching stay inside the page (job fast-taps, review of 93ceb3806): no skeleton is drawn, the list keeps its place, and the row that was pressed keeps the focus.
//
//   node e2e/visual/switch-check.mjs [--no-build]      exit code 1 when a check fails (a list too short to scroll is a failure too)
//
// On the visual tests' invented backend, 1280 x 800, with 30 chats and 30 calls made up here:
//   Conversations: scroll the list, open a chat in the lower half, then another, then the first again;
//   Calls: scroll down, open a call, close it.
// A MutationObserver writes down every skeleton that is drawn.
import { createRequire } from "node:module";
import path from "node:path";

import { FIXED_NOW } from "./fixtures.mjs";
import { PACKS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const BASE = `/app/tenants/${TENANT}`;
const T = `^/v1/tenants/${TENANT}`;
const pad = (n) => String(n).padStart(2, "0");
const json = (body) => (_req, res) => {
  res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify(body));
};
const chatId = (n) => `aaaaaaaa-aaaa-4aaa-8aaa-0000000001${pad(n)}`;
const callId = (n) => `99999999-9999-4999-8999-0000000001${pad(n)}`;
const CHATS = Array.from({ length: 30 }, (_, i) => ({ lead_id: chatId(i + 1), name: `Customer ${pad(i + 1)}`, display_name: `Customer ${pad(i + 1)}`, company: null, last_at: `2026-10-14T0${(i % 5) + 1}:00:00Z`, last_direction: "in", preview: `Message ${i + 1}`, unread: false, window_open: true, window_expires_at: null, stopped: false, handled_by: "none", channel: "whatsapp" }));
const call = (n) => ({ id: callId(n), direction: "inbound", state: "completed", live: false, who: `Caller ${pad(n)}`, purpose: "inbound", language: "en", created_at: `2026-10-13T0${(n % 9) + 1}:00:00Z`, answered_at: `2026-10-13T0${(n % 9) + 1}:00:04Z`, ended_at: `2026-10-13T0${(n % 9) + 1}:02:00Z`, elapsed_s: 116, duration_s: 116, outcome: "positive", category: "visit_asked", summary_short: "Asked for a visit on Saturday", refuse_reason: null, lead_id: null, task_id: null, sandbox: false, simulated: false, recorded: false, cost_paise: 450, callback_at: null });
const CALLS = Array.from({ length: 30 }, (_, i) => call(i + 1));
const routes = [
  ["GET", new RegExp(`${T}/conversations$`), json({ conversations: CHATS, next_before: null })],
  ["GET", new RegExp(`${T}/conversations/aaaaaaaa-aaaa-4aaa-8aaa-0000000001[0-9]{2}$`), (req, res) => json({ lead_id: req.url.match(/aaaaaaaa-[0-9a-f-]+/)[0], name: "Customer", display_name: "Customer", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, channel: "whatsapp", customer_check: "yes", items: [{ direction: "in", id: "bbbbbbbb-bbbb-4bbb-8bbb-000000000101", at: "2026-10-13T04:00:00Z", text: "Hello" }] })(req, res)],
  ["GET", new RegExp(`${T}/calls$`), json({ items: CALLS, next_cursor: null, updated_at: FIXED_NOW, poll_after_s: 5 })],
  ["GET", new RegExp(`${T}/calls/counts$`), json({ buckets: { all: 30, incoming: 30, outgoing: 0, missed: 0, test: 0, other: 0 }, statuses: { completed: 30, asked_person: 0, cut_short: 0, transferred: 0, no_answer: 0, rejected: 0, spam: 0, live: 0 } })],
  ["GET", new RegExp(`${T}/calls/99999999-9999-4999-8999-0000000001[0-9]{2}$`), (req, res) => json({ ...call(Number(req.url.match(/0000000001(\d\d)/)[1])), name: "Caller", summary: "A made-up call.", end_reason: "goodbye", captured: {}, answers_labelled: [], transcript: [], correction: null, visit_asked: null, call_back: null })(req, res)],
];

const fails = [];
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "switch-check", routes, env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1" } });
const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
const watch = () =>
  page.evaluate(() => {
    window.__sk = 0;
    new MutationObserver((ms) => {
      for (const m of ms) for (const el of m.addedNodes) if (el instanceof Element && (el.matches("[data-skeleton]") || el.querySelector("[data-skeleton]"))) window.__sk++;
    }).observe(document, { subtree: true, childList: true });
  });
let page;
try {
  usePack(PACKS[0]);
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
  await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: sessionCookieValue(), url: WEB_URL }]);
  page = await ctx.newPage();

  // --- Conversations: scroll, open a chat in the lower half, another, the first again
  await page.goto(`${WEB_URL}${BASE}/chats`, { waitUntil: "domcontentloaded", timeout: 90_000 });
  await page.waitForSelector('[data-part="chat-list"] a', { timeout: 60_000 });
  await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => null);
  await watch();
  const rows = page.locator('[data-part="chat-list"] a');
  if ((await rows.count()) < 25) fails.push(`chats: only ${await rows.count()} rows`);
  if (!(await page.evaluate(() => { const ul = document.querySelector('[data-part="chat-list"]'); return !!ul && ul.scrollHeight > ul.clientHeight + 200; }))) fails.push("chats: the list is too short to scroll (the check cannot bite)");
  for (const i of [18, 22, 18]) {
    await rows.nth(i).scrollIntoViewIfNeeded();
    const top0 = await page.evaluate(() => document.querySelector('[data-part="chat-list"]').scrollTop);
    if (top0 < 100) fails.push(`chats: the list was not scrolled down before opening chat ${i + 1} (${top0})`);
    const href = await rows.nth(i).getAttribute("href");
    await rows.nth(i).click();
    await page.waitForFunction((k) => document.querySelectorAll('[data-part="chat-list"] a')[k]?.getAttribute("aria-current") === "true", i, { timeout: 30_000 });
    await page.waitForTimeout(700);
    const st = await page.evaluate(() => ({ sk: window.__sk, top: document.querySelector('[data-part="chat-list"]')?.scrollTop ?? -1, focus: document.activeElement?.getAttribute("href") ?? null }));
    if (st.sk > 0) fails.push(`chats ${i + 1}: a skeleton was drawn (${st.sk}x so far)`);
    if (st.top !== top0) fails.push(`chats ${i + 1}: the list's scroll moved (${top0} -> ${st.top})`);
    if (st.focus !== href) fails.push(`chats ${i + 1}: the focus is not on the row (${st.focus})`);
  }
  console.log(`chats: skeleton draws ${await page.evaluate(() => window.__sk)}`);

  // --- Calls: scroll down, open, close
  await page.goto(`${WEB_URL}${BASE}/calls`, { waitUntil: "domcontentloaded", timeout: 90_000 });
  await page.waitForSelector('[data-part="call-toggle"]', { timeout: 60_000 });
  await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => null);
  await watch();
  const toggles = page.locator('[data-part="call-toggle"]');
  const nCalls = await toggles.count();
  if (nCalls < 20) fails.push(`calls: only ${nCalls} rows (a page shows 20)`);
  const k = Math.min(20, nCalls - 1);
  await toggles.nth(k).scrollIntoViewIfNeeded();
  const y0 = await page.evaluate(() => window.scrollY);
  if (y0 < 200) fails.push(`calls: the page was not scrolled down before opening (${y0})`);
  await toggles.nth(k).click();
  await page.waitForFunction((n) => document.querySelectorAll('[data-part="call-toggle"]')[n]?.getAttribute("aria-expanded") === "true", k, { timeout: 30_000 });
  await page.waitForTimeout(800);
  const open = await page.evaluate(() => ({ sk: window.__sk, y: window.scrollY, focus: document.activeElement?.getAttribute("data-part") }));
  if (open.sk > 0) fails.push(`calls: a skeleton was drawn on opening (${open.sk}x)`);
  if (open.y < 100) fails.push(`calls: the page jumped to the top on opening (${open.y})`);
  if (open.focus !== "call-toggle") fails.push(`calls: the focus is not on the row after opening (${open.focus})`);
  await toggles.nth(k).click();
  await page.waitForFunction((n) => document.querySelectorAll('[data-part="call-toggle"]')[n]?.getAttribute("aria-expanded") === "false", k, { timeout: 30_000 });
  await page.waitForTimeout(800);
  const closed = await page.evaluate(() => ({ sk: window.__sk, y: window.scrollY, rows: document.querySelectorAll('[data-part="call-toggle"]').length, focusPart: document.activeElement?.getAttribute("data-part"), focusIndex: [...document.querySelectorAll('[data-part="call-toggle"]')].indexOf(document.activeElement) }));
  if (closed.sk > 0) fails.push(`calls: a skeleton was drawn on closing (${closed.sk}x)`);
  if (closed.rows < 20) fails.push(`calls: the list lost rows on closing (${closed.rows})`);
  if (closed.y < 100) fails.push(`calls: the page went to the top on closing (${open.y} -> ${closed.y})`);
  if (Math.abs(closed.y - y0) > 2) fails.push(`calls: closing did not bring the page back to where it was before opening (${y0} -> ${closed.y})`);
  if (closed.focusPart !== "call-toggle" || closed.focusIndex !== k) fails.push(`calls: the focus is not on the row after closing (${closed.focusPart} #${closed.focusIndex})`);
  console.log(`calls: rows ${nCalls}, skeleton draws ${closed.sk}, scrollY ${y0} -> ${open.y} -> ${closed.y}`);
} finally {
  await browser.close();
  await app.close();
}
console.log(fails.length ? `FAILED:\n- ${fails.join("\n- ")}` : "SWITCH CHECK PASSED");
process.exit(fails.length ? 1 : 0);
