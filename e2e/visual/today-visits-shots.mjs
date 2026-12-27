// Pictures and checks of Today's visits and of the Outbox names (owner, 27 Dec 2026): the visual tests' invented backend (no database, no keys, no real person). The clock stands at Wednesday 14 October 2026, 10:30 in India.
//   node e2e/visual/today-visits-shots.mjs [--no-build] --out DIR
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { FIXED_NOW } from "./fixtures.mjs";
import { PACKS, sessionCookieValue, startApp, TENANT, usePack, WEB_DIR, WEB_URL } from "./shell-env.mjs";

const { chromium } = createRequire(import.meta.url)(path.join(WEB_DIR, "node_modules", "playwright-core"));
const at = process.argv.indexOf("--out");
const OUT = path.resolve(at > 0 ? process.argv[at + 1] : "shots-today-visits");
const call = (n) => `99999999-9999-4999-8999-0000000001${String(n).padStart(2, "0")}`;
const LEAD = "55555555-5555-4555-8555-555555555501";
const MON = "2026-10-19T05:30:00+00:00"; // Monday, 11 in the morning in India
const TUE = "2026-10-20T10:30:00+00:00";
// five calls: Meena asked three times for the same hour (she said her name in one of them), Ravi once, and one caller whose number alone is known
const CALLS = [[1, "Meena", MON], [2, null, MON], [3, null, MON], [4, "Ravi Kumar", "2026-10-16T06:30:00+00:00"], [5, null, TUE]];
const phoneOf = (n) => (n <= 3 ? "+910000000101" : `+91000000010${n}`);
const back = (n) => ({ phone: phoneOf(n), on_do_not_call: false, expires_at: "2026-10-28T10:00:00Z" });
const needs = CALLS.map(([n, , when]) => ({ kind: "visit_requested", id: call(n), customer: n === 5 ? "Customer ending 105" : "A caller", city: null, agent: "followup_desk", summary: "A caller wants to visit.", at: `2026-10-14T04:${String(50 - n).padStart(2, "0")}:00Z`, amount_paise: null, target: { type: "phone_call", id: call(n) }, ref: when, call_back: back(n) }));
const detail = ([n, name, when]) => ({
  id: call(n), direction: "inbound", state: "completed", live: false, who: name ?? "Customer ending 101", name, purpose: "inbound", language: "en", created_at: `2026-10-14T04:${50 - n}:00Z`, answered_at: null, ended_at: null, elapsed_s: 70, duration_s: 70, outcome: "positive", category: "visit_asked",
  summary_short: "Wants to come and see what you have.", refuse_reason: null, lead_id: null, sandbox: false, simulated: false, cost_paise: 0, summary: null, end_reason: "goodbye", captured: { ...(name ? { name } : {}), visit_at: when }, transcript: [], correction: null,
  visit_asked: { at: when, day_text: null, time_text: null, bookable: true, reason: null }, call_back: back(n),
});
const visit = (n, who, starts, status) => ({ id: `88888888-8888-4888-8888-8888888889${n}0`, lead_id: LEAD, contact_id: null, customer: null, contact_name: who, who, city: null, date: starts.slice(0, 10), starts_at: starts, ends_at: starts.replace(":00:00Z", ":30:00Z"), party_size: 1, purpose: null, note: null, status, source: "staff", outcome: null, order_id: null, advance_requested: false, advance_paise: null, confirmation_message_id: null, reminder_message_id: null, confirmation_sent: false, reminder_sent: false, cancel_reason: null, created_at: "2026-10-13T08:30:00Z", confirmed_at: null, arrived_at: null, closed_at: null });
const VISITS = [visit(1, "Priya S.", "2026-10-14T09:00:00Z", "confirmed"), visit(2, "Anita R.", "2026-10-14T06:30:00Z", "booked"), visit(3, "Sunil V.", "2026-10-17T06:00:00Z", "booked")];
const SHOP = "Sri Visual Silks";
const base = { lead_id: LEAD, contact_id: null, city: null, channel: "whatsapp", model_flagged: false, uncertain: false, disclosure_added: false, scheduled_for: null, edited_at: null, decided_at: null, sent_at: null, failure_code: null, media: [], gloss_en: null, events: null, flags: [], language: "en", category: "followup", source: "assistant", created_at: "2026-10-14T03:30:00Z" };
const words = `${SHOP}\n\nYour visit is booked for Mon, 19 Oct, 11 am.\nReply RESCHEDULE to change it.`;
const msg = (n, over) => ({ ...base, id: `66666666-6666-4666-8666-6666666667${String(n).padStart(2, "0")}`, text: words, ...over });
const TABS = {
  waiting: [msg(1, { customer: "Meena", status: "needs_approval", reason: "money", reason_text: "It mentions money. A person decides.", text: "Hello Meena,\nthe price is 500 rupees." })],
  scheduled: [msg(2, { customer: "Ravi Kumar", status: "queued", reason: "quiet_hours", reason_text: "It waits for the morning.", scheduled_for: "2026-10-15T03:30:00Z" })],
  sent: [msg(3, { customer: "Meena", status: "sent", reason: "auto_allowed", reason_text: "Allowed to go automatically.", sent_at: "2026-10-14T03:31:00Z" }), msg(4, { customer: "Customer ending 105", status: "sent", reason: "auto_allowed", reason_text: "Allowed to go automatically.", sent_at: "2026-10-14T03:20:00Z" })],
  blocked: [msg(5, { customer: "Meena", status: "blocked", reason: "no_opt_in", reason_text: "The customer has not agreed to WhatsApp messages." }), msg(6, { customer: "Ravi Kumar", status: "blocked", reason: "stopped", reason_text: "The customer said stop." }), msg(7, { customer: "Customer ending 105", status: "blocked", reason: "no_phone", reason_text: "There is no phone number." })],
};
const T = `^/v1/tenants/${TENANT}`;
const json = (body) => (req, res) => {
  res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify(typeof body === "function" ? body(new URL(req.url, "https://x").searchParams) : body));
};
let FULL = false; // the asked hour is full (one picture)
const TODAY_VISITS = VISITS.filter((v) => v.date === "2026-10-14").map((v) => ({ id: v.id, lead_id: LEAD, starts_at: v.starts_at, who: v.who, extra: 0, topic: null, status: v.status === "booked" ? "requested" : "confirmed", visit_status: v.status }));
// the menu's numbers of the same story: five calls that are three rows, no businesses to look at
const COUNTS = { needs_you: 3, visit_repeats: 2, prospects_needing_owner: 0, new_leads: 3, live_calls: 1, unread_chats: 2, followups_due: 0, visits_today: 2, quotes_waiting: 0, ai_team_working: 1, call_minutes: null, ai_usage: null, plan: "payg", as_of: "2026-10-14T05:00:00Z" };
const JOB = "7a7a7a7a-0000-4000-8000-000000000001";
const job = { id: JOB, kind: "store_visits", custom_name: null, enabled: true, status: "done", result: { code: "reminders_today", params: { sent: 3, confirmed: 2 } }, needs_you: 5, last_run_at: "2026-10-14T03:42:00Z", fix: null, plan_gate: null };
const routes = [
  ["GET", new RegExp(`${T}/today$`), json({ cards: { waiting: 5, money_held_paise: 0, orders_open: 0 }, needs_you: needs, recent: [] })],
  ["GET", new RegExp(`${T}/call-requests$`), json({ items: [], next_cursor: null })],
  ["GET", new RegExp(`${T}/quotes$`), json([])],
  ["GET", new RegExp(`${T}/outbox/approvals$`), json({ items: [], next_cursor: null })],
  ["GET", new RegExp(`${T}/visits$`), json((q) => ({ from: q.get("from") ?? "2026-10-14", to: q.get("to") ?? "2026-10-14", items: VISITS }))],
  ["GET", new RegExp(`${T}/visits/confirmation$`), json({ will_send: true, reason: null, ticked: true, when: "now" })],
  ["GET", new RegExp(`${T}/visits/slots$`), json((q) => ({ date: q.get("date"), open: true, reason: null, slot_minutes: 60, max_parallel: 2, slots: [10, 11, 12, 13, 14, 15, 16, 17, 18].map((h) => ({ start: `${h}:00`, starts_at: `${q.get("date")}T${String(h - 6).padStart(2, "0")}:30:00Z`, ends_at: `${q.get("date")}T${String(h - 5).padStart(2, "0")}:30:00Z`, capacity: 2, free: FULL && h === 11 ? 0 : 2, past: false })) }))],
  ["GET", new RegExp(`${T}/visits/today$`), json({ date: "2026-10-14", items: TODAY_VISITS })],
  ["GET", new RegExp(`${T}/nav-counts$`), json(COUNTS)],
  ["GET", new RegExp(`${T}/prospects$`), json({ items: [], next_cursor: null })],
  ["GET", new RegExp(`${T}/prospects/stats$`), json({ total: 0, by_status: {} })],
  ["GET", new RegExp(`${T}/jobs$`), json({ jobs: [job] })],
  ["GET", new RegExp(`${T}/jobs/today$`), json({ jobs: [job], needs_you: [] })],
  ["GET", new RegExp(`${T}/outbox/summary$`), json({ waiting: 1, scheduled: 1, sent: 2, blocked: 3, due_now: 0, held_for_later: 1 })],
  ["GET", new RegExp(`${T}/outbox/messages$`), json((q) => ({ items: TABS[q.get("tab") ?? "sent"] ?? [], next_cursor: null }))],
  ...CALLS.map((c) => ["GET", new RegExp(`${T}/calls/${call(c[0])}$`), json(detail(c))]),
];

usePack(PACKS[0]);
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "today-visits", routes, env: { DESIGN_V6: "1", APP_V4: "1", TODAY_V5: "1", TODAY_OPEN: "1", JOBS: "1" } });
const problems = [];
const must = (ok, what) => (ok ? console.log(`ok   ${what}`) : (problems.push(what), console.log(`FAIL ${what}`)));
const home = `${WEB_URL}/app/tenants/${TENANT}`;
try {
  mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch(process.env.VISUAL_CHANNEL ? { channel: process.env.VISUAL_CHANNEL } : {}); // VISUAL_CHANNEL=chrome: the installed Chrome, headless with a profile of its own
  for (const [size, viewport] of [["desktop", { width: 1440, height: 1000 }], ["laptop", { width: 1280, height: 800 }], ["phone", { width: 390, height: 844 }]])
    for (const [theme, lang] of [["light", "en"], ["dark", "en"], ["light", "te"]]) {
      const name = `${size}-${theme}${lang === "en" ? "" : `-${lang}`}`;
      const context = await browser.newContext({ viewport, deviceScaleFactor: 2, colorScheme: theme, timezoneId: "Asia/Kolkata", reducedMotion: "reduce" });
      await context.addCookies([["sme_consent", "1.a0"], ["sme_lang", lang], ["sme_theme", theme], ["sb-127-auth-token", sessionCookieValue()]].map(([k, value]) => ({ name: k, value, url: WEB_URL })));
      await context.clock.install({ time: new Date(FIXED_NOW) });
      const page = await context.newPage();
      page.on("pageerror", (e) => problems.push(`${name}: page error: ${e}`));
      const shot = (what, whole = false) => page.screenshot({ path: path.join(OUT, `${what}-${name}.jpg`), type: "jpeg", quality: 88, fullPage: whole });
      await page.goto(home, { waitUntil: "networkidle", timeout: 60_000 });
      const rows = page.locator('[data-needs-row^="visit_requested"]');
      must((await rows.count()) === 3, `${name}: five calls are three rows (${await rows.count()})`);
      const first = await rows.first().innerText();
      if (lang === "en") must(/Meena/.test(first) && /asked 3 times/i.test(first), `${name}: the first row names Meena and says asked 3 times`);
      must((await page.locator('[data-part="row-book-visit"]').count()) === 3, `${name}: every row has Book visit`);
      const cut = await page.locator('[data-needs-row^="visit_requested"] h3').evaluateAll((els) => els.filter((e) => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().height > 46).map((e) => e.textContent));
      must(cut.length === 0, `${name}: the day and the time are in view, two lines at most ${JSON.stringify(cut)}`);
      const covered = await page.evaluate(() => {
        const n = document.querySelector('[data-part="now-label"]')?.getBoundingClientRect();
        return !n || [...document.querySelectorAll('[data-pin="visit"] b')].some((e) => ((r) => r.left < n.right && r.right > n.left && r.top < n.bottom && r.bottom > n.top)(e.getBoundingClientRect()));
      });
      must(!covered, `${name}: the Now label covers no name`);
      const needsCount = await page.locator("#needs-you [data-count]").first().getAttribute("data-count");
      must(needsCount === "3", `${name}: Needs you counts the three rows, as the menu does (${needsCount})`);
      const spoken = await page.locator("main").innerText();
      if (lang === "en") must(/\b3 things\b/.test(spoken) && !/\b5 things\b/.test(spoken), `${name}: the headline says the same number`);
      if (size !== "phone") must((await page.locator("nav a", { hasText: lang === "en" ? "Today" : "ఈరోజు" }).first().innerText()).includes("3"), `${name}: the menu says the same number`);
      await page.clock.runFor(5000);
      const ask = page.locator("[data-live-ask]"); // the notification question of the whole app
      if (await ask.count()) {
        if (lang === "en") await shot("notification-box");
        await ask.locator('[data-part="no"]').click();
      }
      const lined = await page.locator('#needs-you button, #needs-you a, [data-part="next-visits"] a').evaluateAll((els) => els.filter((e) => getComputedStyle(e).textDecorationLine.includes("underline")).map((e) => e.textContent));
      must(lined.length === 0, `${name}: nothing to press is underlined ${JSON.stringify(lined)}`);
      must(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `${name}: nothing runs over the side`);
      must((await page.locator('[data-part="next-visits"]').innerText()).includes("Priya"), `${name}: Next visits lists the booked visit`);
      await shot("today", true);
      if (lang !== "en") {
        await context.close();
        continue;
      }
      const review = page.locator('[data-part="job-review"]');
      must((await review.count()) === 1, `${name}: the visits job has Review`);
      if (await review.count()) {
        await review.first().click();
        await page.waitForTimeout(300);
        must(page.url().endsWith("#visits-waiting") && (await page.locator('[data-needs="show-everything"]').count()) === 1, `${name}: Review shows the waiting visits`);
        await shot("review");
      }
      await page.locator('[data-part="row-book-visit"]').first().focus();
      await page.keyboard.press("Enter");
      await page.waitForTimeout(800);
      must((await page.getByLabel("Name").inputValue()) === "Meena" && /WhatsApp/.test(await page.locator("#needs-you article").first().innerText()), `${name}: the booking has the name and says about the WhatsApp confirmation`);
      await page.locator("#needs-you").screenshot({ path: path.join(OUT, `booking-${name}.jpg`), type: "jpeg", quality: 88 });
      FULL = true;
      await page.goto(home, { waitUntil: "networkidle", timeout: 60_000 });
      await page.locator('[data-part="row-book-visit"]').first().click();
      await page.locator('[data-part="slot-taken"]').waitFor({ timeout: 10_000 }).catch(() => null);
      must((await page.locator('[data-part="slot-taken"]').count()) === 1 && (await page.locator('[data-part="book-visit-form"] [aria-pressed="true"]').count()) === 0 && (await page.locator('[data-part="book-visit-form"] [type="submit"]').isDisabled()), `${name}: a full time is said, not picked, and cannot be booked`);
      await page.locator("#needs-you").screenshot({ path: path.join(OUT, `booking-full-${name}.jpg`), type: "jpeg", quality: 88 });
      FULL = false;
      for (const tab of Object.keys(TABS)) {
        await page.goto(`${home}/outbox?tab=${tab}`, { waitUntil: "networkidle", timeout: 60_000 });
        const names = await page.locator('[data-part="outbox-name"]').allInnerTexts();
        must(names.length === TABS[tab].length && names.every((n, i) => n.trim() === TABS[tab][i].customer), `${name}: Outbox ${tab} names ${JSON.stringify(names)}`);
        must((await page.locator('[data-part="preview"]').first().innerText()).trim() !== SHOP, `${name}: Outbox ${tab}: the preview is not the shop's name`);
        if (tab === "sent" || tab === "blocked") await shot(`outbox-${tab}`);
      }
      await context.close();
    }
  await browser.close();
  if (app.standIn.misses.size) console.log(`no fixture for: ${[...app.standIn.misses].join(", ")}`);
} finally {
  await app.close();
}
console.log(problems.length ? `today-visits: ${problems.length} problem(s)` : `today-visits: all good, pictures in ${OUT}`);
if (problems.length) process.exitCode = 1;
