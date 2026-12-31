// The first full flow of "Messages to parents" (31 Dec 2026): choose what, the form, who (the class), the preview with the real text, the approval, and the result with "Simulated, nothing was sent",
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
const OUT = path.resolve(i > 0 ? process.argv[i + 1] : "school-flow-out");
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
const send = (res, body) => { res.writeHead(200, { "content-type": "application/json" }); res.end(JSON.stringify(body)); };
const T = `/v1/tenants/${TENANT}`;
const routes = [
  ["GET", new RegExp(`^${T}/campaigns$`), (req, res) => send(res, LIST)],
  ["GET", new RegExp(`^${T}/campaigns/(ca0000\\d\\d-[0-9a-f-]+)$`), (req, res, m) => send(res, detail([EXAM, FEE, PTM, INFO].find((c) => c.id === m[1]) ?? EXAM))],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/preview$`), (req, res) => send(res, PREVIEW)],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/results$`), (req, res) => send(res, RESULTS)],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/simulations$`), (req, res) => send(res, SIMS)],
  ["GET", new RegExp(`^${T}/campaigns/[0-9a-f-]+/recipients$`), (req, res) => send(res, RECIPIENTS)],
  ["GET", new RegExp(`^${T}/institution/programmes$`), (req, res) => send(res, edu.PROGRAMMES_JSON)],
];

const pack = PACKS.find((p) => p.short === "school");
usePack(pack);
const { close } = await startApp({ build: false, log: "school-flow", env: { ...STAGING_FLAGS, DESIGN_V6: "1", SCHOOL_MESSAGES_SCREENS: "1", MARKS_SCREENS: "mock" }, routes });
try {
  const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
  const cookie = sessionCookieValue();
  const base = `/app/tenants/${TENANT}`;
  const steps = [
    ["1-hub", `${base}/announcements`],
    ["2-form", `${base}/announcements/new?kind=exam`],
    ["3-who", `${base}/announcements/${ID(1)}?tab=audience`],
    ["4-preview-approve", `${base}/announcements/${ID(1)}?tab=approve`],
    ["5-result-simulated", `${base}/announcements/${ID(1)}?tab=results`],
  ];
  // warm the server once (the first page of a fresh server is slow on a busy machine)
  await fetch(`${WEB_URL}${base}`, { headers: { cookie: `sme_consent=1.a0; sb-127-auth-token=${cookie}` }, redirect: "manual", signal: AbortSignal.timeout(240000) }).catch(() => null);
  for (const [label, w, h] of [["laptop", 1440, 900], ["phone", 390, 844]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
    await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: cookie, url: WEB_URL }]);
    const page = await ctx.newPage();
    for (const [name, url] of steps) {
      await page.goto(`${WEB_URL}${url}`, { waitUntil: "domcontentloaded", timeout: 120_000 });
      await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => null);
      await page.waitForTimeout(1500);
      await page.screenshot({ path: path.join(OUT, `${name}-${label}.png`), fullPage: label === "phone" });
      console.log(`${label} ${name}: ${(await page.locator("h1").first().textContent().catch(() => "")) ?? ""}`);
    }
    await ctx.close();
  }
  await browser.close();
} finally {
  await close();
}
