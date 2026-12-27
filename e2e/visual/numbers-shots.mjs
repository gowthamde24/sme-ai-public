// The Phone numbers page (owner, 27 Dec 2026: "look better, and simpler") on the visual tests' invented backend: made-up numbers and people, no database, no keys, no network after the build.
//   node e2e/visual/numbers-shots.mjs [--no-build] [--out DIR]
// Pictures: one number, three numbers with extra lines and different AI employees, being set up, verification needed, no number yet; desktop, phone, dark, Telugu. Checks: no sideways scroll, no underlined
// action, the number and the sentence of "calls at the same time" are said once. Exit code 1 when a check fails. VISUAL_CHANNEL=chrome uses the installed browser.
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { PACKS, STAGING_FLAGS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const at = process.argv.indexOf("--out");
const OUT = path.resolve(at > 0 ? process.argv[at + 1] : "/Volumes/Stack19/stack19/v2-overnight/shots-numbers");
const PAGE = `${WEB_URL}/app/tenants/${TENANT}/phone-number`;
const fails = [];
const check = (ok, what) => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}`);
  if (!ok) fails.push(what);
};

const id = (n) => `77777777-7777-4777-8777-77777777770${n}`;
const EMP = (n) => `66666666-6666-4666-8666-66666666660${n}`;
const number = (n, over = {}) => ({ id: id(n), number: `+91900000000${n}`, type: "mobile", state: "calls_on", label: null, ready_hint: null, monthly_price_paise: 49900, paid_until: "2026-11-02T18:29:59Z", takes_real_calls: true, ...over });
const person = (n, name, main) => ({ id: EMP(n), name, role_code: "custom", status: "on", is_default: main, languages: ["en"], calls_today: 0 });
const TEAM = [person(1, "Vijaya", true), person(2, "Arjun", false), person(3, "Meera", false)];
const extra = (n) => ({ id: `88888888-8888-4888-8888-88888888880${n}`, status: "active", working: true, paid_until: "2026-11-02T18:29:59Z", cancel_at_period_end: false, grace_until: null });
const KYC = { state: "verified", account_type: "business", step: null, steps: {}, missing: [], reason: null };
const SCENES = {
  one: { numbers: [number(1)], team: TEAM.slice(0, 1), by: [null], total: 1, busy: 0, extra: [], kyc: KYC },
  three: { numbers: [number(1), number(2, { type: "landline" }), number(3)], team: TEAM, by: [null, EMP(2), EMP(3)], total: 3, busy: 1, extra: [extra(1), extra(2)], kyc: KYC },
  setup: { numbers: [number(1, { state: "getting_ready", ready_hint: "activation_pending", takes_real_calls: false })], team: TEAM.slice(0, 1), by: [null], total: 1, busy: 0, extra: [], kyc: KYC },
  verify: { numbers: [number(1, { state: "kyc_pending", takes_real_calls: false })], team: TEAM.slice(0, 1), by: [null], total: 1, busy: 0, extra: [], kyc: { ...KYC, state: "created", step: "pan" } },
  none: { numbers: [], team: TEAM.slice(0, 1), by: [], total: 0, busy: 0, extra: [], kyc: { ...KYC, state: "not_started", account_type: null } },
};
let scene = SCENES.one;
const T = `/v1/tenants/${TENANT}`;
const get = (tail, body) => ["GET", new RegExp(`^${T}/${tail}$`), (_req, res) => {
  res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify(body()));
}];
const routes = [
  get("numbers", () => ({ numbers: scene.numbers })),
  get("phone-lines", () => ({ total: scene.total, in_use: scene.busy, lines: Array.from({ length: scene.total }, (_, i) => ({ n: i + 1, state: i < scene.busy ? "on_call" : "open" })) })),
  get("extra-lines", () => ({ enabled: true, price_rupees: 199, cap: 10, numbers: scene.numbers.length, included: 1, total: scene.total, can_add: scene.numbers.length > 0, extra: scene.extra })),
  get("employees", () => ({ employees: scene.team, limit: 10 })),
  get("employees/lines", () => ({ lines: scene.numbers.map((n, i) => ({ id: n.id, number: n.number, employee_id: scene.by[i], answering: scene.by[i] !== null, calls_on: n.state === "calls_on" })), calls_at_once: scene.total })),
  get("phone-kyc/business", () => scene.kyc),
  get("assistant/status", () => ({ state: "live", can_go_live: true, missing: [], using_defaults: [], phone_number_state: "ready" })),
  get("whatsapp/account", () => ({ configured: true, status: "active", waba_id: "100000000000001", phone_number_id: "100000000000002", display_phone: "+91 90000 00009", coexistence: false, token_ref: "EXAMPLE", token_available: true, updated_at: null, number_use: "business_only" })),
];
const FLAGS = { PHONE_PICKER: "1", KYC_PER_CLIENT: "1", CALLS_PANEL: "1", PHONE_LINES_SCREENS: "1", EXTRA_LINES: "1", EMPLOYEES: "1", EMPLOYEE_COPY: "1", ASSISTANT_STATUS: "1" };

const DESK = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };
const SHOTS = [
  { name: "1-desktop-one-number", scene: "one", size: DESK },
  { name: "2-desktop-three-numbers", scene: "three", size: DESK },
  { name: "3-desktop-no-number", scene: "none", size: DESK },
  { name: "4-desktop-being-set-up", scene: "setup", size: DESK },
  { name: "5-phone-one-number", scene: "one", size: PHONE },
  { name: "6-desktop-dark", scene: "three", size: DESK, theme: "dark" },
  { name: "7-phone-three-dark", scene: "three", size: PHONE, theme: "dark" },
  { name: "9-desktop-verification-needed", scene: "verify", size: DESK },
  { name: "10-phone-telugu", scene: "one", size: PHONE, lang: "te" },
  { name: "11-phone-no-number", scene: "none", size: PHONE },
  // with the switch for giving a number back on (off today): "More" and "Change" open
  { name: "8-desktop-more-and-change-open", scene: "three", size: DESK, open: true, env: { NUMBER_RELEASE: "1" } },
];

mkdirSync(OUT, { recursive: true });
usePack(PACKS[0]);
async function run(shots, build, env) {
  const { close, standIn } = await startApp({ build, log: "numbers-shots", env: { ...STAGING_FLAGS, ...FLAGS, ...env }, routes });
  const browser = await chromium.launch(process.env.VISUAL_CHANNEL ? { channel: process.env.VISUAL_CHANNEL } : {});
  try {
    for (const s of shots) {
      scene = SCENES[s.scene];
      const theme = s.theme ?? "light";
      const ctx = await browser.newContext({ viewport: s.size, deviceScaleFactor: 2, ignoreHTTPSErrors: true, colorScheme: theme, timezoneId: "Asia/Kolkata" });
      await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: s.lang ?? "en", url: WEB_URL }, { name: "sme_theme", value: theme, url: WEB_URL }, { name: "sb-127-auth-token", value: sessionCookieValue(), url: WEB_URL }]);
      const p = await ctx.newPage();
      await p.goto(PAGE, { waitUntil: "domcontentloaded", timeout: 60_000 });
      await p.waitForSelector(s.scene === "none" ? '[data-part="no-number"]' : '[data-part="my-number"]', { timeout: 30_000 });
      await p.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => null);
      await p.waitForTimeout(600);
      if (s.open) {
        await p.locator('[data-part="card-more"]').first().click();
        await p.locator('[data-part="who-change"]').nth(1).click();
        await p.waitForTimeout(300);
      }
      check(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), `${s.name}: no sideways scroll`);
      const lined = await p.evaluate(() => [...document.querySelectorAll("main a, main button, main summary")].filter((e) => getComputedStyle(e).textDecorationLine.includes("underline")).map((e) => e.textContent));
      check(lined.length === 0, `${s.name}: no underlined action (${lined.join(" | ")})`);
      if (s.scene === "one" && !s.lang) {
        const text = await p.locator("main").innerText();
        check(text.split("90000 00001").length === 2, `${s.name}: the number is said once`);
        check(text.split("199").length === 2, `${s.name}: one button for a further line`);
      }
      await p.screenshot({ path: path.join(OUT, `${s.name}.png`), fullPage: true });
      await ctx.close();
    }
    console.log("not answered by the stand-in:", [...standIn.misses].join(", ") || "nothing");
  } finally {
    await browser.close();
    await close();
  }
}
await run(SHOTS.filter((s) => !s.env), !process.argv.includes("--no-build"), {});
await run(SHOTS.filter((s) => s.env), false, { NUMBER_RELEASE: "1" });
if (fails.length > 0) {
  console.error(`${fails.length} check(s) failed`);
  process.exit(1);
}
