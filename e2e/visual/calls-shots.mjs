// Pictures of the Calls page with a call opened under its row (owner, 27 Dec 2026), against the visual tests' invented backend: made-up people, made-up numbers, nothing is called, sent or saved.
//
//   node e2e/visual/calls-shots.mjs [--no-build] [--out DIR]
//
// Writes calls-desktop-closed, -desktop-open, -desktop-expanded, -dark-open, -phone-open, -phone-talk (jpg). It also presses: a row opens, the same row closes, the keyboard reaches "Teach this", and nothing covers or overflows the page.
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { FIXED_NOW, LEAD } from "./fixtures.mjs";
import { PACKS, sessionCookieValue, startApp, TENANT, usePack, WEB_DIR, WEB_URL } from "./shell-env.mjs";

const { chromium } = createRequire(import.meta.url)(path.join(WEB_DIR, "node_modules", "playwright-core"));
const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const OUT = path.resolve(arg("out", "/Volumes/Stack19/stack19/v2-overnight/shots-calls"));
const id = (n) => `99999999-9999-4999-8999-0000000000d${n}`;
const call = (n, over) => ({ id: id(n), direction: "inbound", state: "completed", live: false, who: "Meena", purpose: "inbound", language: "te", created_at: "2026-10-14T04:40:00Z", answered_at: "2026-10-14T04:40:04Z", ended_at: "2026-10-14T04:42:10Z", elapsed_s: 126, duration_s: 126, outcome: "positive", category: "visit_asked", summary_short: "Asked for a visit on Saturday", refuse_reason: null, lead_id: null, task_id: null, sandbox: false, simulated: false, recorded: false, cost_paise: 450, callback_at: null, ...over });
const ROWS = [
  call(1, { who: "Ravi (made up)", created_at: "2026-10-14T04:52:00Z", category: "call_back_later", summary_short: "Wants a call back this afternoon", language: "en" }),
  call(2, { who: "Meena (made up)", lead_id: LEAD, qualification: "qualified" }),
  call(3, { who: "Anita (made up)", state: "no_answer", outcome: null, category: null, summary_short: null, elapsed_s: 0, duration_s: 0, cost_paise: 0, created_at: "2026-10-14T03:10:00Z" }),
  call(4, { who: "Kiran (made up)", direction: "outbound", created_at: "2026-10-13T11:20:00Z", summary_short: "Interested, asked for the opening hours", category: "interested" }),
  call(5, { who: "Meena (made up)", lead_id: LEAD, created_at: "2026-10-12T09:05:00Z", summary_short: "Asked where you are", category: "interested", elapsed_s: 64, duration_s: 64 }),
  call(6, { who: "Test caller", test_call: true, created_at: "2026-10-12T06:30:00Z", summary_short: "Asked about prices", category: "interested" }),
];
const A = "assistant";
const C = "caller";
const LINES = [
  [A, "నమస్తే! నేను ఈ బిజినెస్ AI అసిస్టెంట్‌ని. ఎలా సహాయం చేయగలను?", "Namaste! I am this business's AI assistant. How can I help?"],
  [C, "శనివారం వచ్చి చూడాలని అనుకుంటున్నాం. వీలవుతుందా?", "We are thinking of coming to see it on Saturday. Is that possible?"],
  [A, "తప్పకుండా. శనివారం ఉదయం పది నుంచి సాయంత్రం ఏడు వరకు తెరిచి ఉంటుంది.", "Certainly. We are open on Saturday from ten in the morning to seven in the evening."],
  [C, "పదకొండు గంటలకు వస్తాం.", "We will come at eleven o'clock."],
  [A, "సరే, శనివారం పదకొండు గంటలు. ఎంత మంది వస్తారు?", "Fine, Saturday at eleven. How many of you will come?"],
  [C, "ముగ్గురం.", "Three of us."],
  [A, "ముగ్గురు. మీ పేరు చెప్పగలరా?", "Three. May I have your name?"],
  [C, "మీనా.", "Meena."],
  [A, "ధన్యవాదాలు మీనా గారు. పార్కింగ్ బిల్డింగ్ వెనకాల ఉంది.", "Thank you, Meena. Parking is behind the building."],
  [C, "ధర ఎంత ఉంటుంది?", "What will the price be?"],
  [A, "ధరలు మా టీమ్ చెబుతారు. శనివారం మీకు అన్నీ చూపిస్తారు.", "Our team gives the prices. They will show you everything on Saturday."],
  [C, "సరే, థ్యాంక్స్.", "All right, thanks."],
];
const DETAIL = {
  ...ROWS[1],
  name: "Meena",
  summary: "Meena will come with two others on Saturday at 11 and asked about the price. The assistant said that the team gives prices.",
  end_reason: "goodbye",
  captured: { visit_day: "Saturday" },
  answers_labelled: [{ key: "people", text: "How many people?", type: "number", value: 3 }],
  transcript: LINES.map(([who, text, text_en], i) => ({ who, text, text_en, t: i * 6 })),
  correction: null,
  visit_asked: { at: "2026-10-17T05:30:00Z", day_text: "Saturday", time_text: "11", bookable: true, reason: null },
  call_back: { phone: "+919000000001", on_do_not_call: false, expires_at: "2026-10-28T10:00:00Z" },
};
const T = `^/v1/tenants/${TENANT}`;
const json = (body) => (_req, res) => {
  res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify(body));
};
const routes = [
  ["GET", new RegExp(`${T}/calls$`), json({ items: ROWS, next_cursor: null, updated_at: FIXED_NOW, poll_after_s: 5 })],
  ["GET", new RegExp(`${T}/calls/counts$`), json({ buckets: { all: 6, incoming: 5, outgoing: 1, missed: 1, test: 1, other: 0 }, statuses: { completed: 5, asked_person: 0, cut_short: 0, transferred: 0, no_answer: 1, rejected: 0, spam: 0, live: 0 } })],
  ["GET", new RegExp(`${T}/calls/${id(2)}$`), json(DETAIL)],
  ["GET", new RegExp(`${T}/customers/${LEAD}/timeline$`), json({ items: [], next_cursor: null })],
];

usePack(PACKS[0]);
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "calls-shots", routes, env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1" } });
const problems = [];
const must = (ok, what) => (ok ? console.log(`ok   ${what}`) : (problems.push(what), console.log(`FAIL ${what}`)));
const list = `${WEB_URL}/app/tenants/${TENANT}/calls`;
try {
  mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch(process.env.VISUAL_CHANNEL ? { channel: process.env.VISUAL_CHANNEL } : {}); // VISUAL_CHANNEL=chrome: the installed Chrome, headless with a profile of its own, where Playwright's own browser is not there
  const open = async (theme, viewport, extra = {}) => {
    const context = await browser.newContext({ viewport, deviceScaleFactor: 2, colorScheme: theme, timezoneId: "Asia/Kolkata", reducedMotion: "reduce", ...extra });
    await context.addCookies([["sme_consent", "1.a0"], ["sme_lang", "en"], ["sme_theme", theme], ["sb-127-auth-token", sessionCookieValue()]].map(([name, value]) => ({ name, value, url: WEB_URL })));
    await context.clock.install({ time: new Date(FIXED_NOW) });
    const page = await context.newPage();
    page.on("pageerror", (e) => problems.push(`page error: ${e}`));
    return page;
  };
  const shot = (page, name) => page.screenshot({ path: path.join(OUT, `calls-${name}.jpg`), type: "jpeg", quality: 88 });
  const wide = async (page, what) => must(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `${what}: nothing runs over the side`);
  const row = (page, n) => page.locator(`[data-call="${id(n)}"] [data-part="call-toggle"]`);

  const d = await open("light", { width: 1440, height: 1000 });
  await d.goto(list, { waitUntil: "networkidle", timeout: 60_000 });
  must((await d.locator('[data-part="call-panel"]').count()) === 0, "nothing is open when the page loads");
  await shot(d, "desktop-closed");
  await row(d, 2).click();
  await d.locator('[data-part="call-panel"]').waitFor();
  await d.waitForLoadState("networkidle");
  must(d.url().endsWith(`/calls/${id(2)}`), "a press opens the call and puts it in the address");
  must(await row(d, 2).evaluate((e) => e === document.activeElement), "the focus is on the pressed row");
  await wide(d, "desktop");
  const slot = d.locator('[data-part="teach-slot"]').nth(1);
  const seen = () => slot.evaluate((e) => getComputedStyle(e).opacity);
  must((await seen()) === "0", "Teach this is not shown under every message");
  await d.locator('[data-part="call-lines"] [data-who="assistant"]').nth(1).hover();
  must((await seen()) === "1", "pointing at a message shows Teach this");
  await shot(d, "desktop-open");
  await d.mouse.move(5, 5);
  await slot.locator("button").focus();
  must((await seen()) === "1", "the keyboard focus shows Teach this");
  await d.locator('[data-part="call-expand"]').click();
  await d.evaluate(() => window.scrollTo(0, document.querySelector('[data-part="call-panel"]').getBoundingClientRect().top + window.scrollY + 200));
  const bar = await row(d, 2).evaluate((e) => e.closest("div.relative, div.sticky").getBoundingClientRect().top);
  must(Math.abs(bar - 51) <= 1, `the row stays at the top of its opened part (${bar})`);
  await shot(d, "desktop-expanded");
  await row(d, 2).click();
  await d.locator('[data-part="call-panel"]').waitFor({ state: "detached" });
  must(d.url().endsWith("/calls") && (await row(d, 2).evaluate((e) => e === document.activeElement)), "a second press closes it, the focus stays on the row");

  const k = await open("dark", { width: 1440, height: 1000 });
  await k.goto(`${list}/${id(2)}`, { waitUntil: "networkidle", timeout: 60_000 });
  must(await row(k, 2).isVisible(), "a link to a call opens it");
  await shot(k, "dark-open");

  const m = await open("light", { width: 390, height: 844 }, { hasTouch: true, isMobile: true });
  await m.goto(`${list}/${id(2)}`, { waitUntil: "networkidle", timeout: 60_000 });
  const top = await row(m, 2).evaluate((e) => e.getBoundingClientRect().top);
  must(top > 40 && top < 400, `phone: the call from a link is in view (${Math.round(top)} px from the top)`);
  await wide(m, "phone");
  await shot(m, "phone-open");
  await m.locator('[data-part="call-transcript"]').scrollIntoViewIfNeeded();
  await m.locator('[data-part="call-lines"] [data-who="assistant"]').nth(0).tap();
  must((await m.locator('[data-part="teach-slot"]').nth(0).boundingBox()).height > 40, "phone: a tap on a message shows Teach this");
  await m.locator('[data-part="call-transcript"]').evaluate((e) => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 150));
  await shot(m, "phone-talk");
  await browser.close();
  if (app.standIn.misses.size) console.log(`calls-shots: no fixture for: ${[...app.standIn.misses].join(", ")}`);
  console.log(`calls-shots: pictures in ${OUT}`);
} finally {
  await app.close();
}
if (problems.length) {
  console.log(problems.join("\n"));
  process.exitCode = 1;
}
