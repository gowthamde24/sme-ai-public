// The simple message form of "Messages to parents" (31 Dec 2026): the exam and the parent-meeting forms, the confirm page and the one-page result,
// on the visual tests' invented backend with a school and made-up campaigns (every name is synthetic).
//   node e2e/visual/school-flow-shots.mjs [--out DIR]     (uses the last visual build; VISUAL_CHROME = a Chrome to drive; SCHOOL_MESSAGES_SCREENS is set here)
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { PACKS, STAGING_FLAGS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const ts = require(path.join(WEB_DIR, "node_modules", "typescript"));
const i = process.argv.indexOf("--out");
const OUT = path.resolve(i > 0 ? process.argv[i + 1] : "school-message-out");
mkdirSync(OUT, { recursive: true });

/** The repo's own synthetic fixtures (TypeScript, no imports): compiled here and read as data. */
async function fixtures(file) {
  const code = ts.transpileModule(readFileSync(path.join(WEB_DIR, file), "utf8"), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
  return import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`);
}
const camp = await fixtures("lib/api/campaigns-fixtures.ts");
const edu = await fixtures("lib/api/education-fixtures.ts");

const ID = (n) => `ca0000${String(n).padStart(2, "0")}-0000-4000-8000-000000000001`;
const school = (n, over) => ({ ...camp.CAMPAIGN_JSON, id: ID(n), audience_kind: "import", audience_filter: null, call_after_step: null, call_wait_hours: 24, total_amount_paise: 0, ...over });
const EXAM = school(1, { name: "Term 2 exam dates", kind: "exam", status: "draft", language: "en", wa_template_id: null, steps: [{ offset_days: 0, time: "10:00" }], recipients: 31,
  message_text: "Dear parent, the Term 2 exams start on 5 January and end on 16 January. The timetable is on the notice board. {{business}}" });
const FEE = school(2, { name: "Fee reminder, October", kind: "fee_due", status: "running", language: "en", recipients: 18, total_amount_paise: 41250000, message_text: "Dear parent, the fee of {{amount}} is due on {{due_date}}. {{business}}", approved_by: "11111111-1111-4111-8111-111111111111", approved_at: "2026-10-12T06:00:00+00:00" });
const PTM = school(3, { name: "Parent meeting, Class 5", kind: "ptm", status: "draft", language: "te", recipients: 16, message_text: "Parent meeting for Class 5 on Saturday at 10 am in the school hall. {{business}}" });
const INFO = school(4, { name: "Holiday homework", kind: "info", status: "approved", language: "hi", recipients: 31, message_text: "Holiday homework is on the school page. {{business}}", approved_by: "11111111-1111-4111-8111-111111111111", approved_at: "2026-12-29T06:00:00+00:00" });
const LIST = { items: [EXAM, FEE, PTM, INFO], next_cursor: null };
const detail = (c) => ({ ...c, issues: [], issue_text: {}, sending_on: true });
const sample = (n, body) => ({ recipient_id: `4c000000-0000-4000-8000-00000000000${n}`, labels: [n === 1 ? "first" : n === 2 ? "longest" : "random"], body, amount_paise: null, due_date: "2026-12-31" });
const PREVIEW = { campaign: EXAM, samples: [sample(1, "Dear parent, the Term 2 exams start on 5 January and end on 16 January. The timetable is on the notice board. Vidya Public School (example)"), sample(2, "Dear parent, the Term 2 exams start on 5 January and end on 16 January. The timetable is on the notice board. Vidya Public School (example)"), sample(3, "Dear parent, the Term 2 exams start on 5 January and end on 16 January. The timetable is on the notice board. Vidya Public School (example)")],
  samples_sha256: camp.SHA, content_sha256: camp.SHA2, recipients: 31, total_amount_paise: 0, first_due: null, last_due: null, disclosure: "This message is from the school's AI assistant. Reply STOP to stop messages.", issues: [], issue_text: {}, sending_on: true };
const RESULTS = { campaign_id: ID(1), status: "done", recipients: 31, by_state: { planned: 0, sent: 0, delivered: 0, read: 0, blocked: 2, skipped: 0, held: 0, failed: 0 }, by_reason: { no_opt_in: 2 }, by_day: [], delivered_total: 0, replied: 0, paid_after_reminder: { recipients: 0, amount_paid_paise: 0, amount_paise: 0 }, closed: {}, calls: { open: 0, done: 0, outcomes: {} } };
const EXAM_TE = "ప్రియమైన తల్లిదండ్రులారా, టర్మ్ 2 పరీక్షలు జనవరి 5న మొదలై జనవరి 16న ముగుస్తాయి. టైమ్‌టేబుల్ నోటీస్ బోర్డ్‌లో ఉంది. {{business}}";
const names = ["Meena's parent", "Ravi's parent", "Anitha's parent", "Suresh's parent", "Lakshmi's parent", "Kiran's parent"];
const SIMS = { items: names.map((n, k) => ({ id: `5e000000-0000-4000-8000-00000000000${k + 1}`, kind: "exam", contact_id: `22222222-2222-4222-8222-22222222220${k + 1}`, contact_name: `${n} (synthetic)`, language: k % 2 ? "te" : "en", text: (k % 2 ? EXAM_TE : EXAM.message_text).replace("{{business}}", "Vidya Public School (example)"), made_at: "2026-12-30T10:00:00Z" })) };
const RECIPIENTS = names.map((n, k) => ({ ...camp.RECIPIENT_JSON, id: `4c000000-0000-4000-8000-00000000010${k}`, seq: k + 1, contact_id: `22222222-2222-4222-8222-22222222220${k + 1}`, contact_name: `${n} (synthetic)`, amount_paise: null, reference: null, due_date: "2026-12-31", steps: [{ step_no: 1, scheduled_for: "2026-12-30T10:00:00Z", status: "planned", reason: null }] }));
let approved = false;
const send = (res, body, status = 200) => { res.writeHead(status, { "content-type": "application/json" }); res.end(JSON.stringify(body)); };
const readBody = (req) => new Promise((resolve) => { let d = ""; req.on("data", (c) => (d += c)); req.on("end", () => resolve(d)); });
const T = `/v1/tenants/${TENANT}`;
const TEXT_EN = "Hello, Class 5 Term 2 exams start on 5 January. The last exam is on 16 January. All the best! – Vidya Public School (example)";
const cur = () => ({ ...EXAM, name: "Exam dates, Term 2, Class 5", status: approved ? "done" : "draft", message_text: "Hello, Class 5 Term 2 exams start on 5 January. The last exam is on 16 January. All the best! – {{business}}" });
const routes = [
  ["GET", new RegExp(`^${T}/campaigns$`), (req, res) => send(res, LIST)],
  ["PUT", new RegExp(`^${T}/campaigns/[0-9a-f-]+$`), async (req, res) => { await readBody(req); approved = false; send(res, { campaign: cur(), created: true, back_to_draft: false }); }],
  ["PUT", new RegExp(`^${T}/institution/announcements/[0-9a-f-]+/audience$`), async (req, res) => { await readBody(req); send(res, { added: 31, skipped: [{ row: 1, reason: "no_phone" }, { row: 2, reason: "no_phone" }], recipients: 31 }); }],
  ["POST", new RegExp(`^${T}/campaigns/[0-9a-f-]+/approve$`), async (req, res) => { await readBody(req); approved = true; send(res, { campaign: cur(), planned_steps: 31, past_steps: 0, sending_on: true }); }],
  ["GET", new RegExp(`^${T}/campaigns/(ca0000\\d\\d-[0-9a-f-]+)$`), (req, res, m) => send(res, detail(m[1] === ID(1) ? cur() : ([FEE, PTM, INFO].find((c) => c.id === m[1]) ?? cur())))],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/preview$`), (req, res) => send(res, { ...PREVIEW, campaign: cur(), samples: [sample(1, TEXT_EN)] })],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/results$`), (req, res) => send(res, RESULTS)],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/simulations$`), (req, res) => send(res, { items: SIMS.items.map((x) => ({ ...x, text: TEXT_EN, language: "en" })) })],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/recipients$`), (req, res) => send(res, RECIPIENTS)],
  ["GET", new RegExp(`^${T}/institution/programmes$`), (req, res) => send(res, edu.PROGRAMMES_JSON)],
  ["GET", new RegExp(`^${T}/billing/access$`), (req, res) => send(res, { access: "full", demo: true })],
];

const pack = PACKS.find((p) => p.short === "school");
usePack(pack);
const { close } = await startApp({ build: false, log: "school-message", env: { ...STAGING_FLAGS, DESIGN_V6: "1", SCHOOL_MESSAGES_SCREENS: "1", MARKS_SCREENS: "mock" }, routes });
try {
  const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
  const cookie = sessionCookieValue();
  const base = `/app/tenants/${TENANT}`;
  await fetch(`${WEB_URL}${base}`, { headers: { cookie: `sme_consent=1.a0; sb-127-auth-token=${cookie}` }, redirect: "manual", signal: AbortSignal.timeout(240000) }).catch(() => null);
  for (const [label, w, h] of [["laptop", 1440, 900], ["phone", 390, 844]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
    await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: cookie, url: WEB_URL }]);
    const page = await ctx.newPage();
    const shot = async (name) => { await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => null); await page.waitForTimeout(1200); await page.screenshot({ path: path.join(OUT, `${name}-${label}.png`), fullPage: true }); console.log(`${label} ${name}: ${(await page.locator("h1").first().textContent().catch(() => "")) ?? ""}`); const bub = await page.evaluate(() => { const e = document.querySelector("[data-part=msg-bubble]"); if (!e) return null; const c = getComputedStyle(e); return { bg: c.backgroundColor, color: c.color, radius: c.borderRadius, cls: e.className.slice(0, 80), outVar: getComputedStyle(document.documentElement).getPropertyValue("--chat-out"), root: document.querySelector("[data-ui]")?.getAttribute("data-ui") }; }); if (process.env.SHOTS_DEBUG) console.log(JSON.stringify(bub)); };
    approved = false;
    await page.goto(`${WEB_URL}${base}/announcements`, { waitUntil: "domcontentloaded", timeout: 120_000 });
    await shot("1-hub");
    await page.goto(`${WEB_URL}${base}/announcements/new?kind=exam`, { waitUntil: "domcontentloaded", timeout: 120_000 });
    await page.waitForSelector("#msf-title", { timeout: 60_000 });
    await page.waitForTimeout(800);
    await page.fill("#msf-title", "Term 2");
    await page.fill("#msf-first", "2027-01-05");
    await page.fill("#msf-last", "2027-01-16");
    await page.check("input[name=msf-who][type=radio] >> nth=1");
    await page.selectOption("#msf-section", { index: 1 }).catch(() => null);
    await page.fill("#msf-day", "2027-01-02");
    await page.check("input[type=checkbox]");
    await shot("2-exam-form");
    await page.getByRole("button", { name: /Check and send/ }).click();
    await page.waitForURL(/\/send$/, { timeout: 60_000 });
    await shot("3-confirm");
    await page.locator("[data-part=send]").click();
    await page.waitForURL(new RegExp(`/announcements/${ID(1)}$`), { timeout: 60_000 }).catch(() => null);
    await shot("4-result");
    await page.goto(`${WEB_URL}${base}/announcements/new?kind=ptm`, { waitUntil: "domcontentloaded", timeout: 120_000 });
    await page.waitForSelector("#msf-first", { timeout: 60_000 });
    await page.waitForTimeout(800);
    await page.fill("#msf-first", "2027-02-06");
    await page.fill("#msf-time", "10:00");
    await page.fill("#msf-place", "the school hall");
    await page.fill("#msf-teacher", "Ms Rao");
    await shot("5-parent-meeting-form");
    await ctx.close();
  }
  await browser.close();
} finally {
  await close();
}
