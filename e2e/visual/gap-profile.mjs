// What fills the time between the waves of reads of Today (job fast-taps, 31 Dec 2026): a CPU profile of the web server, its event loop delay and every outgoing fetch (the API and the Auth server alike), for
//   A: one signed-in reload of Today (after two warm-up loads),
//   B: the same reload while six menu links have just been hovered (six prefetches run on the server at the same time).
//
//   node e2e/visual/gap-profile.mjs [--no-build] [--out DIR]
//
// The stand-in answers each read after STAND_IN_DELAY_MS (default 40 here: the network is not what is measured), with the production flags (bootstrap, Today summary). The server's CPU here is a laptop's, so only the SHAPE and the order are comparable with production, not the milliseconds.
import { mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { PACKS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const OUT = path.resolve(arg("out", "/Volumes/Stack19/stack19/v2-overnight/gap-profile"));
rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
process.env.STAND_IN_DELAY_MS ||= "40";
process.env.GAP_OUT = OUT;
process.env.WEB_NODE_OPTIONS_EXTRA = `--require ${path.join(HERE, "gap-preload.cjs")}`;
process.env.WEB_NODE_ARGS = `--cpu-prof --cpu-prof-dir=${OUT}`; // (a command-line option of node: NODE_OPTIONS does not allow it)
const BASE = `/app/tenants/${TENANT}`;
const PRODUCTION = { BOOTSTRAP: "1", TODAY_SUMMARY_SCREENS: "1", REQUEST_MEMO: "1", TODAY_OPEN: "1", TASK_SCREENS: "1", OUTREACH_SCREENS: "1", LEADS_SCREENS: "1" };
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "gap-profile", env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1", ...PRODUCTION } });
const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });
const windows = [];
try {
  usePack(PACKS[0]);
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, ignoreHTTPSErrors: true, colorScheme: "light", timezoneId: "Asia/Kolkata" });
  await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: "light", url: WEB_URL }, { name: "sb-127-auth-token", value: sessionCookieValue(), url: WEB_URL }]);
  const page = await ctx.newPage();
  await page.goto(`${WEB_URL}${BASE}`, { waitUntil: "domcontentloaded", timeout: 120_000 });
  await page.waitForLoadState("networkidle", { timeout: 60_000 }).catch(() => null);
  for (let i = 0; i < 2; i++) {
    await page.reload({ waitUntil: "load", timeout: 120_000 });
    await page.waitForTimeout(2500);
  }
  const run = async (name, before) => {
    if (before) await before();
    const t0 = Date.now();
    await page.reload({ waitUntil: "load", timeout: 120_000 });
    const loaded = Date.now();
    await page.waitForTimeout(3500);
    windows.push({ name, from: t0, loaded, to: Date.now() });
  };
  for (let i = 0; i < 3; i++) await run(`A${i + 1}: one reload`);
  const rows = page.locator("[data-nav-scroll] a[data-nav-row]");
  for (let i = 0; i < 2; i++)
    await run(`B${i + 1}: reload with six prefetches`, async () => {
      const n = Math.min(6, await rows.count());
      for (let k = 0; k < n; k++) {
        const box = await rows.nth(k).boundingBox();
        if (box) await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
      }
    });
  await ctx.close();
} finally {
  await browser.close();
  await app.close();
}
await new Promise((r) => setTimeout(r, 1500));
writeFileSync(path.join(OUT, "windows.json"), JSON.stringify(windows));

// ---- analysis ----
const fetchFile = JSON.parse(readFileSync(path.join(OUT, "fetch.json"), "utf8"));
const eld = JSON.parse(readFileSync(path.join(OUT, "eld.json"), "utf8"));
const serverNow = (epoch) => epoch - fetchFile.origin; // ms since the server started
const label = (r) => (r.path.startsWith("/auth/") ? "AUTH" : r.path.startsWith("/v1/") ? "API " : r.host.includes("127.0.0.1") ? "OTHER" : "EXT ");
console.log(`\n=== outgoing fetches and event loop, per window (ms from the start of the reload; the server's own clock) ===`);
for (const w of windows) {
  const a = serverNow(w.from);
  const b = serverNow(w.to);
  const rows = fetchFile.log.filter((r) => r.start >= a - 50 && r.start <= b).sort((x, y) => x.start - y.start);
  console.log(`\n--- ${w.name}: page loaded after ${w.loaded - w.from} ms; ${rows.length} outgoing fetches (${rows.filter((r) => label(r) === "AUTH").length} to Auth)`);
  for (const r of rows.slice(0, 70)) console.log(`${String(Math.round(r.start - a)).padStart(6)} -> ${String(Math.round(r.end - a)).padStart(6)}  ${label(r)} ${r.m} ${r.path}${r.status ? "" : " ERR"}`);
  const blocks = eld.series.filter((s) => s.t >= a && s.t <= b && s.max > 20).map((s) => `${Math.round(s.t - a)}ms:${Math.round(s.max)}`);
  const worst = eld.series.filter((s) => s.t >= a && s.t <= a + 4000).reduce((m, s) => Math.max(m, s.max), 0);
  console.log(`event loop: worst block in the first 4 s ${Math.round(worst)} ms; intervals with a block over 20 ms (time:ms): ${blocks.join(" ") || "none"}`);
}
// CPU profile: self time per function over the whole run
const prof = readdirSync(OUT).filter((f) => f.endsWith(".cpuprofile")).sort();
console.log(`\n=== CPU profile (${prof.length} file(s)) ===`);
for (const file of prof) {
  const p = JSON.parse(readFileSync(path.join(OUT, file), "utf8"));
  const byId = new Map(p.nodes.map((n) => [n.id, n]));
  const self = new Map();
  let total = 0;
  p.samples.forEach((id, i) => {
    const dt = (p.timeDeltas[i] ?? 0) / 1000;
    const n = byId.get(id);
    const cf = n.callFrame;
    const key = `${cf.functionName || "(anonymous)"}  ${cf.url.replace(/^.*\/(apps\/web\/|\.next\/server\/|node_modules\/)/, "$1")}:${cf.lineNumber + 1}`;
    self.set(key, (self.get(key) ?? 0) + dt);
    total += dt;
  });
  const idle = [...self.entries()].filter(([k]) => /^\((idle|program|garbage collector)\)/.test(k)).map(([k, v]) => `${k.split("  ")[0]} ${Math.round(v)} ms`).join(", ");
  console.log(`${file}: ${Math.round(total)} ms sampled; ${idle}`);
  const top = [...self.entries()].filter(([k]) => !/^\((idle|program)\)/.test(k)).sort((x, y) => y[1] - x[1]).slice(0, 12);
  for (const [k, v] of top) console.log(`${String(Math.round(v)).padStart(7)} ms  ${k}`);
}
