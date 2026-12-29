// The visual tests (job BX): pictures of the main screens (Today, Visits, Outbox, Catalogue, a lead page, Settings, the landing page) at a phone width (360) and on a desktop, light and dark, in English and Telugu,
// compared with the pictures kept in baselines/<platform>/. Runs on its own invented backend (stand-in.mjs): no database, no keys, no network after the build, so it can run in CI without secrets.
//
//   node e2e/visual/run.mjs                 # compare with the baselines (exit 1 if a picture changed)
//   node e2e/visual/run.mjs --update        # (re)write the baselines of this platform
//   options: --only today,landing   --no-build (reuse the last visual build)   --out DIR (where changed pictures and diffs go; default e2e/visual/out, git-ignored)   --full (whole-page pictures for a review; never with --update)
//
// What it starts, all on this machine, all stopped again by its own process ids: the stand-in backend (https, port 54999), the web app built with the stand-in's addresses (port 3014, `next start`).
// The browser clock and the server clock are both pinned to 14 Oct 2026 10:30 India time; the language, the colour scheme, the cookie notice and the signed-in session are set by cookies and media features, never by clicking.
import { execFileSync, spawn } from "node:child_process";
import { createRequire } from "node:module";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { CALL_DONE, CALL_LIVE, FIXED_NOW, LEAD, SESSION_USER, TENANT } from "./fixtures.mjs";
import { startStandIn } from "./stand-in.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const WEB_DIR = path.join(HERE, "..", "..", "apps", "web");
const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));

const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const flag = (name) => process.argv.includes(`--${name}`);
const UPDATE = flag("update");
const ONLY = (arg("only", "") || "").split(",").map((s) => s.trim()).filter(Boolean);
const OUT = path.resolve(arg("out", path.join(HERE, "out")));
const PLATFORM = process.platform; // fonts and anti-aliasing differ by system: each system keeps its own pictures
const BASELINES = path.join(HERE, "baselines", PLATFORM);
const STAND_IN_PORT = 54999;
const WEB_PORT = 3014;
const STAND_IN_URL = `https://127.0.0.1:${STAND_IN_PORT}`;
const WEB_URL = `http://127.0.0.1:${WEB_PORT}`;

// a picture differs when more than this share of its pixels differ by more than DELTA (of 255) in any colour channel
const DELTA = 24;
const MAX_SHARE = 0.002;

const SCREENS = [
  { id: "today", path: `/app/tenants/${TENANT}`, signedIn: true },
  { id: "visits", path: `/app/tenants/${TENANT}/visits`, signedIn: true },
  { id: "outbox", path: `/app/tenants/${TENANT}/outbox`, signedIn: true },
  { id: "catalogue", path: `/app/tenants/${TENANT}/catalogue`, signedIn: true },
  { id: "lead", path: `/app/tenants/${TENANT}/leads/${LEAD}`, signedIn: true },
  { id: "settings", path: `/app/tenants/${TENANT}/settings`, signedIn: true },
  { id: "office", path: `/app/tenants/${TENANT}/office`, signedIn: true }, // the plush office (job CJ): stills only here (the layer files are refused), so the picture is the same every run
  { id: "landing", path: "/", signedIn: false },
  // app v4 (APP_V4=1 only: the page is a 404 without it)
  { id: "customer", path: `/app/tenants/${TENANT}/customers/${LEAD}`, signedIn: true, v4: true },
  { id: "calls", path: `/app/tenants/${TENANT}/calls`, signedIn: true, v4: true },
  // job test-call (TEST_CALL_SCREENS=1 only: the owner's "Place a test call"): the form with a goal the API would refuse, the "real phone call" step, the gate's refusal in plain words, and the status of a placed call
  { id: "tc-bad", path: `/app/tenants/${TENANT}/calls?test=1`, signedIn: true, v4: true, testcall: true, prep: "tc:bad" },
  { id: "tc-sure", path: `/app/tenants/${TENANT}/calls?test=1`, signedIn: true, v4: true, testcall: true, prep: "tc:sure" },
  { id: "tc-refused", path: `/app/tenants/${TENANT}/calls?test=1`, signedIn: true, v4: true, testcall: true, prep: "tc:refused" },
  { id: "tc-status", path: `/app/tenants/${TENANT}/calls?test=1&call=${CALL_LIVE}`, signedIn: true, v4: true, testcall: true },
  { id: "leads", path: `/app/tenants/${TENANT}/lead-desk`, signedIn: true, v4: true },
  // lead sources with the consent tick (JOBS=mock SOURCE_CARDS_SCREENS=mock): Google Ads (steps + tick), missed calls, IndiaMART (27 Dec 2026: these could not be connected without the tick)
  { id: "src-google", path: `/app/tenants/${TENANT}/lead-sources?card=google_ads`, signedIn: true, v4: true, prep: "src:google_ads" },
  { id: "src-missed", path: `/app/tenants/${TENANT}/lead-sources?card=missed_calls`, signedIn: true, v4: true, prep: "src:missed_calls" },
  { id: "src-indiamart", path: `/app/tenants/${TENANT}/lead-sources?card=indiamart`, signedIn: true, v4: true, prep: "src:indiamart" },
  { id: "money", path: `/app/tenants/${TENANT}/money`, signedIn: true, v4: true },
  { id: "catalogue-low", path: `/app/tenants/${TENANT}/catalogue`, signedIn: true, v4: true },
  { id: "map", path: `/app/tenants/${TENANT}/map`, signedIn: true, v4: true },
  { id: "finder", path: `/app/tenants/${TENANT}/retailers`, signedIn: true, v4: true },
  // the live-call bar (owner, 9 Nov 2026): the stand-in API has one live call, so every v4 page shows it; two pages are enough to see it
  { id: "live-today", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true },
  { id: "live-money", path: `/app/tenants/${TENANT}/money`, signedIn: true, v4: true },
  { id: "call-live", path: `/app/tenants/${TENANT}/calls/${CALL_LIVE}`, signedIn: true, v4: true },
  { id: "call-done", path: `/app/tenants/${TENANT}/calls/${CALL_DONE}`, signedIn: true, v4: true },
  // the AI team's report and helpers also need AI_TEAM_SCREENS=mock (the made-up day and stand-up of lib/api/ai-team-fixtures.ts)
  { id: "aiteam-report", path: `/app/tenants/${TENANT}/ai-team?tab=report`, signedIn: true, v4: true },
  { id: "aiteam-remake", path: `/app/tenants/${TENANT}/ai-team?tab=report`, signedIn: true, v4: true, prep: "remake" }, // "Make it again" pressed: the left menu must keep its width in the picture (owner's question, 9 Nov)
  { id: "aiteam-helpers", path: `/app/tenants/${TENANT}/ai-team?tab=helpers`, signedIn: true, v4: true },
  // voice typing (owner decision, 9 Nov 2026) on Train how it talks: needs BROWSER_VOICE=1 and TALK_TRAINING_SCREENS=1; a fake voice socket and a fake microphone stand in (see `voice` below)
  // the one-line fields of app v4 (owner, 9 Nov 2026: a before and after picture of every field that got a microphone): the search box (Ctrl+K)
  // app v4 parts 8 and 9: the Settings tabs of Limits, Plan and Notifications
  { id: "settings-limits", path: `/app/tenants/${TENANT}/settings?section=limits`, signedIn: true, v4: true },
  { id: "settings-plan", path: `/app/tenants/${TENANT}/settings?section=plan`, signedIn: true, v4: true },
  { id: "settings-notifications", path: `/app/tenants/${TENANT}/settings?section=notifications`, signedIn: true, v4: true },
  { id: "everything", path: `/app/tenants/${TENANT}/everything`, signedIn: true, v4: true },
  { id: "field-palette", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, prep: "palette" },
  { id: "field-palette-listening", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, prep: "palette-listening" },
  // before and after pictures of the other fields that got a microphone (owner, 9 Nov 2026)
  { id: "field-correct", path: `/app/tenants/${TENANT}/calls/${CALL_DONE}`, signedIn: true, v4: true, prep: "correct" },
  { id: "field-outbox", path: `/app/tenants/${TENANT}/outbox`, signedIn: true, v4: true, prep: "edit" },
  { id: "field-needs", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, prep: "edit" },
  { id: "field-evidence", path: `/app/tenants/${TENANT}/leads/${LEAD}?section=evidence`, signedIn: true, v4: true, prep: "evidence" },
  { id: "field-about", path: `/app/tenants/${TENANT}/settings?section=assistant`, signedIn: true, v4: true, prep: "about" },
  { id: "field-contact", path: `/app/tenants/${TENANT}/leads/${LEAD}`, signedIn: true, v4: true, prep: "contact" },
  { id: "voice-idle", path: `/app/tenants/${TENANT}/ai-team/training`, signedIn: true, v4: true, voice: "idle" },
  { id: "voice-listening", path: `/app/tenants/${TENANT}/ai-team/training`, signedIn: true, v4: true, voice: "listening" },
  { id: "voice-error", path: `/app/tenants/${TENANT}/ai-team/training`, signedIn: true, v4: true, voice: "error" },
  { id: "voice-guided", path: `/app/tenants/${TENANT}/ai-team/training`, signedIn: true, v4: true, voice: "guided" },
  { id: "voice-review", path: `/app/tenants/${TENANT}/ai-team/training`, signedIn: true, v4: true, voice: "review" },
  // the shop owner's first day on a phone (owner, 9 Nov 2026): the sign-in and sign-up pages, then the setup wizard of a brand-new shop (run these with VISUAL_FRESH=1) one step at a time, and the "Finish setting up" card of a shop that has some left (run without it)
  { id: "login", path: "/login", signedIn: false },
  { id: "signup", path: "/signup", signedIn: false },
  { id: "forgot", path: "/auth/forgot", signedIn: false },
  { id: "setup-1", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, wizard: 0 },
  { id: "setup-2", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, wizard: 1 },
  { id: "setup-3", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, wizard: 2 },
  { id: "setup-4", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, wizard: 3 },
  { id: "setup-5", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, wizard: 4 },
  // the pages a shop owner uses most that the screens above do not cover (their words go to the Telugu review list)
  { id: "chats", path: `/app/tenants/${TENANT}/chats`, signedIn: true, v4: true },
  { id: "chats-profile", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000001`, signedIn: true, v4: true, prep: "chat-profile" },
  { id: "chats-search", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000001`, signedIn: true, v4: true, prep: "chat-search" },
  { id: "chats-expanded", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000001`, signedIn: true, v4: true, prep: "chat-expand" },
  { id: "chats-open", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000001`, signedIn: true, v4: true },
  { id: "chats-short2", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000002`, signedIn: true, v4: true, prep: "chat-fill" },
  { id: "chats-short3", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000003`, signedIn: true, v4: true, prep: "chat-fill" },
  { id: "chats-short4", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000004`, signedIn: true, v4: true, prep: "chat-fill" },
  { id: "chats-short5", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000005`, signedIn: true, v4: true, prep: "chat-fill" },
  { id: "catalogue-select", path: `/app/tenants/${TENANT}/catalogue`, signedIn: true, v4: true, prep: "cat-select" },
  { id: "cat-chips", path: `/app/tenants/${TENANT}/catalogue?category=77777777-7777-4777-8777-777777777701`, signedIn: true, v4: true },
  { id: "cat-manage", path: `/app/tenants/${TENANT}/catalogue`, signedIn: true, v4: true, prep: "cat-manage" },
  { id: "cat-put", path: `/app/tenants/${TENANT}/catalogue`, signedIn: true, v4: true, prep: "cat-put" },
  { id: "catalogue-send", path: `/app/tenants/${TENANT}/catalogue`, signedIn: true, v4: true, prep: "cat-send" },
  { id: "chats-longtext", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000001`, signedIn: true, v4: true, prep: "chat-long" },
  { id: "performance-tip", path: `/app/tenants/${TENANT}/performance`, signedIn: true, v4: true, prep: "perf-tip" },
  { id: "price-gst", path: `/app/tenants/${TENANT}/price-list`, signedIn: true, v4: true, prep: "gst:refused" },
  { id: "price-gst-preview", path: `/app/tenants/${TENANT}/price-list`, signedIn: true, v4: true, prep: "gst:preview" },
  { id: "price-gst-question", path: `/app/tenants/${TENANT}/price-list`, signedIn: true, v4: true },
  { id: "chats-card", path: `/app/tenants/${TENANT}/chats/aaaaaaaa-aaaa-4aaa-8aaa-000000000001?card=1`, signedIn: true, v4: true },
  { id: "quotes", path: `/app/tenants/${TENANT}/quotes`, signedIn: true, v4: true },
  { id: "orders", path: `/app/tenants/${TENANT}/orders`, signedIn: true, v4: true },
  { id: "followups", path: `/app/tenants/${TENANT}/followups`, signedIn: true, v4: true },
  { id: "dues", path: `/app/tenants/${TENANT}/dues`, signedIn: true, v4: true },
  { id: "reports", path: `/app/tenants/${TENANT}/report`, signedIn: true, v4: true },
  { id: "help", path: `/app/tenants/${TENANT}/help`, signedIn: true, v4: true },
  // the invitation code (ADR 0077): the Members tab, the Team page, the screen where a person types a code, and a made code (the code is invented)
  { id: "settings-members", path: `/app/tenants/${TENANT}/settings?section=members`, signedIn: true, v4: true },
  { id: "team", path: `/app/tenants/${TENANT}/team`, signedIn: true, v4: true },
  { id: "members-invite", path: `/app/tenants/${TENANT}/team`, signedIn: true, v4: true, prep: "invite" },
  // plain-word errors (the error-words job): three real refusals, each made by an invented answer of the stand-in (VISUAL_ERRORS=1 switches them on; without it these screens are the ordinary ones)
  { id: "err-join", path: "/app/join", signedIn: true, v4: true, prep: "err-join" },
  { id: "err-token", path: `/app/tenants/${TENANT}/team`, signedIn: true, v4: true, prep: "invite" },
  { id: "err-calls", path: `/app/tenants/${TENANT}/calls`, signedIn: true, v4: true, prep: "err-calls" },
  { id: "join", path: "/app/join", signedIn: true, v4: true },
  // "Add a lead" (owner, 9 Nov 2026): before = the Leads page and Add leads as they were; after = the new form, step by step (LEADS_SCREENS=mock; every number is made up)
  { id: "al-leads", path: `/app/tenants/${TENANT}/lead-desk`, signedIn: true, v4: true },
  { id: "al-addleads", path: `/app/tenants/${TENANT}/import`, signedIn: true, v4: true },
  { id: "al-palette", path: `/app/tenants/${TENANT}`, signedIn: true, v4: true, prep: "palette-addlead" },
  { id: "al-form", path: `/app/tenants/${TENANT}/add-lead`, signedIn: true, v4: true },
  { id: "al-filled", path: `/app/tenants/${TENANT}/add-lead`, signedIn: true, v4: true, prep: "addlead:1" },
  { id: "al-read", path: `/app/tenants/${TENANT}/add-lead`, signedIn: true, v4: true, prep: "addlead:2" },
  { id: "al-preview", path: `/app/tenants/${TENANT}/add-lead`, signedIn: true, v4: true, prep: "addlead:3" },
  { id: "al-done", path: `/app/tenants/${TENANT}/add-lead`, signedIn: true, v4: true, prep: "addlead:4" },
  // Train how it talks also needs TALK_TRAINING_SCREENS=1
  { id: "training", path: `/app/tenants/${TENANT}/ai-team/training`, signedIn: true, v4: true },
].filter((s) => (!s.v4 || process.env.APP_V4 === "1") && (!s.testcall || process.env.TEST_CALL_SCREENS === "1"));
// --widths 1024,1280,1366 (owner, 9 Nov 2026): only those desktop widths (named w1024 ...), no phone; one picture each
const WIDTHS = (arg("widths", "") || "").split(",").filter(Boolean); // "1366" or "1366x768" (the height; 800 when not said)
const SIZES = WIDTHS.length ? Object.fromEntries(WIDTHS.map((w) => [`w${w}`, { width: Number(w.split("x")[0]), height: Number(w.split("x")[1] ?? 800) }])) : { phone: { width: 360, height: 780 }, ...(flag("phone390") ? { phone390: { width: 390, height: 844 } } : {}), desktop: { width: flag("wide") ? 1440 : 1280, height: 800 } };
const SCHEMES = ["light", "dark"];
const LANGS = flag("kn") ? ["en", "te", "kn"] : ["en", "te"];
// --combos light-en,dark-en,light-te,light-kn: only these colour-scheme and language pairs (the review set)
const COMBOS = arg("combos", "") ? arg("combos", "").split(",") : null;

const b64url = (s) => Buffer.from(s).toString("base64url");
const jwt = (payload) => `${b64url(JSON.stringify({ alg: "HS256", typ: "JWT" }))}.${b64url(JSON.stringify(payload))}.${b64url("visual-signature")}`;
function sessionCookieValue() {
  const access = jwt({ sub: SESSION_USER.id, aud: "authenticated", role: "authenticated", aal: "aal2", amr: [{ method: "password", timestamp: 1 }, { method: "totp", timestamp: 2 }], session_id: "44444444-4444-4444-8444-444444444444", exp: 4102444800, iat: 1790000000 });
  const session = { access_token: access, token_type: "bearer", expires_in: 3600, expires_at: 4102444800, refresh_token: "visual-refresh", user: SESSION_USER };
  return `base64-${b64url(JSON.stringify(session))}`;
}

async function waitForPort(port, ms = 60_000) {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) {
    const ok = await new Promise((resolve) => {
      const s = net.connect(port, "127.0.0.1", () => (s.destroy(), resolve(true)));
      s.on("error", () => resolve(false));
    });
    if (ok) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`nothing listening on ${port} after ${ms} ms`);
}
const portBusy = (port) =>
  new Promise((resolve) => {
    const s = net.connect(port, "127.0.0.1", () => (s.destroy(), resolve(true)));
    s.on("error", () => resolve(false));
  });

function buildWeb(env) {
  console.log("visual: building the web app against the stand-in (this takes a minute or two)");
  rmSync(path.join(WEB_DIR, ".next"), { recursive: true, force: true });
  execFileSync("npm", ["run", "build"], { cwd: WEB_DIR, env: { ...process.env, ...env }, stdio: ["ignore", "ignore", "inherit"] });
}

/** Compares two images (data URLs) in the browser's canvas: no image library is needed. Returns the share of differing pixels and a diff picture. */
async function compare(page, expected, actual) {
  return page.evaluate(
    async ({ expected, actual, delta }) => {
      const load = (src) =>
        new Promise((resolve, reject) => {
          const img = new Image();
          img.onload = () => resolve(img);
          img.onerror = () => reject(new Error("image did not load"));
          img.src = src;
        });
      const [a, b] = await Promise.all([load(expected), load(actual)]);
      if (a.width !== b.width || a.height !== b.height) return { share: 1, sizeDiffers: `${a.width}x${a.height} vs ${b.width}x${b.height}`, diff: null };
      const draw = (img) => {
        const c = document.createElement("canvas");
        c.width = img.width;
        c.height = img.height;
        const g = c.getContext("2d", { willReadFrequently: true });
        g.drawImage(img, 0, 0);
        return g.getImageData(0, 0, img.width, img.height);
      };
      const da = draw(a);
      const db = draw(b);
      const out = new ImageData(a.width, a.height);
      let different = 0;
      for (let i = 0; i < da.data.length; i += 4) {
        const d = Math.max(Math.abs(da.data[i] - db.data[i]), Math.abs(da.data[i + 1] - db.data[i + 1]), Math.abs(da.data[i + 2] - db.data[i + 2]));
        if (d > delta) {
          different += 1;
          out.data[i] = 255;
          out.data[i + 1] = 0;
          out.data[i + 2] = 80;
          out.data[i + 3] = 255;
        } else {
          out.data[i] = db.data[i];
          out.data[i + 1] = db.data[i + 1];
          out.data[i + 2] = db.data[i + 2];
          out.data[i + 3] = 70;
        }
      }
      const c = document.createElement("canvas");
      c.width = a.width;
      c.height = a.height;
      c.getContext("2d").putImageData(out, 0, 0);
      return { share: different / (a.width * a.height), diff: different ? c.toDataURL("image/png") : null };
    },
    { expected, actual, delta: DELTA },
  );
}

/** The page's voice socket and microphone for the voice-typing pictures: a socket that only the picture's script speaks through (window.__ws), and, for "error", a microphone the browser refuses. */
// VISUAL_PERF=1: speed numbers instead of a picture check (28 Dec 2026): a phone-size window runs with a 4x slower processor and slow 4G (1.6 Mbit/s, 150 ms), a larger one as it is
const PERF_INIT = `(() => {
  const p = { fcp: null, lcp: null, cls: 0, tasks: [], nav: null, js: [] };
  const watch = (type, fn) => { try { new PerformanceObserver((l) => l.getEntries().forEach(fn)).observe({ type, buffered: true }); } catch {} };
  watch("paint", (e) => { if (e.name === "first-contentful-paint") p.fcp = Math.round(e.startTime); });
  const who = (n) => (n ? n.nodeName.toLowerCase() + (n.id ? "#" + n.id : "") + (n.getAttribute && n.getAttribute("data-part") ? "[" + n.getAttribute("data-part") + "]" : "") + ((n.className && n.className.toString().slice(0, 50)) ? "." + n.className.toString().slice(0, 50).replace(/ /g, ".") : "") : "?");
  p.shifts = [];
  watch("largest-contentful-paint", (e) => { p.lcp = Math.round(e.startTime); p.lcpEl = e.element ? who(e.element) + " " + (e.element.textContent || "").slice(0, 30) : (e.url || "").slice(-40); });
  watch("layout-shift", (e) => { if (!e.hadRecentInput) { p.cls += e.value; p.shifts.push(Math.round(e.startTime) + "ms " + e.value.toFixed(3) + " " + (e.sources || []).map((s) => who(s.node)).join(" | ").slice(0, 200)); } });
  watch("longtask", (e) => { p.tasks.push([e.startTime, e.duration]); });
  watch("navigation", (e) => { p.nav = e; });
  p.big = []; p.all = [];
  watch("resource", (e) => { p.all.push([e.name.split("?")[0].split(".").pop().slice(0, 5), e.transferSize || 0, Math.round(e.startTime), Math.round(e.responseEnd)]); if (/woff2?$/.test(e.name.split("?")[0])) (p.fonts = p.fonts || []).push(e.name.split("/").pop().slice(0, 40) + " " + Math.round((e.transferSize || 0) / 1024) + "KB @" + Math.round(e.startTime)); if (e.name.split("?")[0].endsWith(".js")) { p.js.push(e.transferSize || 0); p.big.push([e.name.split("/").pop(), e.transferSize || 0, Math.round(e.startTime), Math.round(e.responseEnd)]); } });
  window.__perf = () => ({ fcp: p.fcp, lcp: p.lcp, cls: Math.round(p.cls * 1000) / 1000, tbt: Math.round(p.tasks.reduce((a, t) => a + Math.max(0, t[1] - 50), 0)), busyUntil: p.tasks.length ? Math.round(Math.max(...p.tasks.map((t) => t[0] + t[1]))) : 0, dcl: p.nav ? Math.round(p.nav.domContentLoadedEventEnd) : null, load: p.nav ? Math.round(p.nav.loadEventEnd) : null, jsKB: Math.round(p.js.reduce((a, b) => a + b, 0) / 1024), jsFiles: p.js.length, byType: Object.fromEntries(Object.entries(p.all.reduce((m, r) => { const t = m[r[0]] || [0, 0, 0]; t[0] += r[1]; t[1] += 1; t[2] = Math.max(t[2], r[3]); m[r[0]] = t; return m; }, {})).map(([k, v]) => [k, Math.round(v[0] / 1024) + "KB x" + v[1] + " done@" + v[2] + "ms"])), nav: p.nav ? { ttfb: Math.round(p.nav.responseStart), docEnd: Math.round(p.nav.responseEnd), docKB: Math.round((p.nav.transferSize || 0) / 1024) } : null, selects: Array.from(document.querySelectorAll("select")).filter((e) => Array.from(e.options).some((o) => /[\u0900-\u0DFF]/.test(o.text))).map((e) => e.getAttribute("aria-label") + " | id=" + e.id + " | " + (e.closest("[data-chat],[data-part],header,nav,aside") ? e.closest("[data-chat],[data-part],header,nav,aside").nodeName + ":" + (e.closest("[data-chat],[data-part],header,nav,aside").getAttribute("data-part") || e.closest("[data-chat],[data-part],header,nav,aside").getAttribute("data-chat") || "") : "") + " | display=" + getComputedStyle(e).display + " w=" + Math.round(e.getBoundingClientRect().width)), optFont: Array.from(document.querySelectorAll("option")).slice(0, 4).map((o) => getComputedStyle(o).fontFamily.slice(0, 50) + " | select: " + (o.parentElement ? getComputedStyle(o.parentElement).fontFamily.slice(0, 50) : "")), indic: (() => { const out = []; document.querySelectorAll("body *").forEach((e) => { const f = getComputedStyle(e).fontFamily; if (/telugu|devanagari|kannada/i.test(f) && e.childNodes.length && Array.from(e.childNodes).some((n) => n.nodeType === 3 && /[\u0900-\u0DFF]/.test(n.nodeValue || ""))) out.push(e.nodeName + (e.id ? "#" + e.id : "") + " " + (e.textContent || "").slice(0, 20)); }); return out.slice(0, 8); })(), chars: (() => { const out = {}; const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n; while ((n = walk.nextNode())) { const t = n.nodeValue; for (let i = 0; i < t.length; i++) { const c = t.charCodeAt(i); if ((c >= 0x900 && c <= 0xDFF) || c === 0x200C || c === 0x200D || c === 0x25CC || (c >= 0x1CD0 && c <= 0x1CFF)) { const k = "U+" + c.toString(16).toUpperCase(); if (!out[k]) out[k] = (n.parentElement ? n.parentElement.nodeName + " " : "") + JSON.stringify(t.slice(Math.max(0, i - 12), i + 12)); } } } document.querySelectorAll("[placeholder],[aria-label],[title],[alt]").forEach((e) => { for (const a of ["placeholder", "aria-label", "title", "alt"]) { const t = e.getAttribute(a) || ""; for (let i = 0; i < t.length; i++) { const c = t.charCodeAt(i); if ((c >= 0x900 && c <= 0xDFF) || c === 0x200C || c === 0x200D || c === 0x25CC) out["attr U+" + c.toString(16)] = a + ":" + t.slice(0, 30); } } }); return out; })(), fonts: p.fonts, lcpEl: p.lcpEl, shifts: p.shifts.slice(0, 6), late: p.big.filter((b) => b[2] > 1500).map((b) => b.join(" ")).slice(0, 12), slow: p.big.slice().sort((a, b) => b[3] - a[3]).slice(0, 4).map((b) => b.join(" ")) });
})();`;
const FAKE_VOICE = (refuse) => `(() => {
  const Real = window.WebSocket;
  window.WebSocket = class { constructor(url) { if (!String(url).includes("/voice-chat")) return new Real(url); this.url = url; this.readyState = 0; this.sent = []; window.__ws = this; setTimeout(() => { this.readyState = 1; this.onopen && this.onopen(); }, 30); } send(d) { this.sent.push(d); } close() { this.readyState = 3; } };
  ${refuse ? "navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('refused', 'NotAllowedError'));" : "const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices); navigator.mediaDevices.getUserMedia = (c) => real(c).catch(() => new MediaStream());"}
})();`;
const say = (page, m) => page.evaluate((x) => window.__ws && window.__ws.onmessage && window.__ws.onmessage({ data: JSON.stringify(x) }), m);
async function prepareVoice(page, kind) {
  const mic = (scope) => page.locator(`${scope} [data-part="mic"]`).first();
  if (kind === "idle") return;
  if (kind === "listening" || kind === "error") {
    await mic('[data-part="tt-greeting"]').click();
    await page.waitForTimeout(400);
    if (kind === "listening") {
      await say(page, { type: "ready", session_id: "s1", language: "te", limits: {} });
      await page.waitForTimeout(150);
      await say(page, { type: "caption", who: "user", text: "నమస్కారం, నేను లక్ష్మి సిల్క్స్ నుండి మాట్లాడుతున్నాను", final: true, spoken: true });
      await page.waitForTimeout(250);
    }
    await page.locator('[data-part="tt-greeting"]').scrollIntoViewIfNeeded();
    return;
  }
  // the guided flow: under "Answers to what customers say"
  await page.locator('[data-part="add-by-speaking"]').first().scrollIntoViewIfNeeded();
  await page.locator('[data-part="add-by-speaking"]').first().click();
  if (kind === "review") {
    await page.locator("#vi-q").fill("Do you have green Kanchi sarees?");
    await page.getByRole("button", { name: /^(Next|తరువాత)$/ }).click();
    await page.locator("#vi-a").fill("Yes, in ten shades. Come to the store or I can send pictures.");
    await page.getByRole("button", { name: /^(Next|తరువాత)$/ }).click();
  }
  await page.locator('[data-part="add-by-speaking-open"]').scrollIntoViewIfNeeded();
}

const dataUrl = (buf) => `data:image/jpeg;base64,${buf.toString("base64")}`;

async function main() {
  for (const port of [STAND_IN_PORT, WEB_PORT]) {
    if (await portBusy(port)) throw new Error(`port ${port} is already in use: this run needs it (it is not killed: free it or wait)`);
  }
  const tmp = mkdtempSync(path.join(os.tmpdir(), "visual-"));
  execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", path.join(tmp, "k.pem"), "-out", path.join(tmp, "c.pem"), "-days", "2", "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"], { stdio: "ignore" });
  const webEnv = { NEXT_PUBLIC_SUPABASE_URL: STAND_IN_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY: "visual-anon", NEXT_PUBLIC_API_BASE_URL: STAND_IN_URL };
  if (!flag("no-build")) buildWeb(webEnv);
  else if (!existsSync(path.join(WEB_DIR, ".next", "BUILD_ID"))) throw new Error("--no-build, but there is no build: run once without it");

  // one invented answer to a POST, for the picture of a made invitation code (Settings > Members): the code is made up
  // the shop's one GST question asks a POST for its PREVIEW (a read: nothing is written); the pictures never press Save
  const gstRoute = ["POST", new RegExp(`^/v1/tenants/${TENANT}/prices/gst$`), (_req, res) => {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ ok: true, preview: true, replace_answered: false, catalogue: 23, entries: 0, lists: 1, list_prices: 19, already_answered: 4 }));
  }];
  const inviteRoute = ["POST", new RegExp(`^/v1/tenants/${TENANT}/invitations$`), (_req, res) => {
    if (process.env.VISUAL_ERRORS) { // the session is about to end (the code of the catalog): the sentence must say to sign in again and check the last save
      res.writeHead(409, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: { code: "token_expiring", message: "Your session is about to expire.", retry_after: null, request_id: "visual" } }));
      return;
    }
    res.writeHead(201, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ invitation: { invitation: { id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01", role: "sales", label: "for the new cutter", status: "pending", created_at: "2026-10-14T05:00:00Z", expires_at: "2026-10-21T05:00:00Z", accepted_at: null, revoked_at: null, code: "K7M2-9QXA-4TRD-8HVN-3ZWB", replayed: false } } }));
  }];
  // the owner's test call: the gate refuses it with a closed reason (the stand-in dials nothing, ever)
  const placeRoute = ["POST", new RegExp(`^/v1/tenants/${TENANT}/calls/place$`), (_req, res) => {
    res.writeHead(409, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ error: { code: "call_not_allowed", message: "That call is not allowed.", retry_after: null, request_id: "visual", reason: "outside_window" } }));
  }];
  const standIn = await startStandIn({ port: STAND_IN_PORT, certPath: path.join(tmp, "c.pem"), keyPath: path.join(tmp, "k.pem"), extraRoutes: [inviteRoute, gstRoute, ["POST", /^\/v1\/invitations\/accept$/, (_req, res) => { // a wrong join code
    res.writeHead(400, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ error: { code: "invitation_invalid", message: "That code is not valid.", retry_after: null, request_id: "visual" } }));
  }], placeRoute] });
  const nextBin = path.join(WEB_DIR, "node_modules", "next", "dist", "bin", "next");
  const web = spawn(process.execPath, [nextBin, "start", "-p", String(WEB_PORT), "-H", "127.0.0.1"], {
    cwd: WEB_DIR,
    env: { ...process.env, ...webEnv, NODE_ENV: "production", NEXT_TELEMETRY_DISABLED: "1", NODE_EXTRA_CA_CERTS: path.join(tmp, "c.pem"), NODE_OPTIONS: `--require ${path.join(HERE, "fake-clock.cjs")}`, VISUAL_FIXED_NOW: FIXED_NOW },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let webLog = "";
  web.stdout.on("data", (d) => (webLog += d));
  web.stderr.on("data", (d) => (webLog += d));
  const stop = async () => {
    try {
      web.kill("SIGTERM"); // our own child, by its own process id
    } catch {
      // already gone
    }
    await standIn.close().catch(() => null);
    rmSync(tmp, { recursive: true, force: true });
  };
  process.on("SIGINT", () => stop().then(() => process.exit(130)));

  let failed = 0;
  try {
    await waitForPort(WEB_PORT);
    const browser = await chromium.launch({ args: ["--force-color-profile=srgb", "--font-render-hinting=none", "--disable-lcd-text", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
    const judge = await (await browser.newContext()).newPage();
    mkdirSync(OUT, { recursive: true });
    if (UPDATE) mkdirSync(BASELINES, { recursive: true });
    const cookieValue = sessionCookieValue();
    const rows = [];
    if (process.env.VISUAL_PERF) {
      // speed mode: the first request of every page after the server started is cold (the document waited 0.6 to 3 s in turn); one unthrottled visit of each measured page first, so the numbers are of a server that has been asked before
      const warm = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1470, height: 835 } });
      await warm.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sb-127-auth-token", value: cookieValue, url: WEB_URL }]);
      const wp = await warm.newPage();
      for (const sc of SCREENS) if (!ONLY.length || ONLY.includes(sc.id)) await wp.goto(`${WEB_URL}${sc.path}`, { waitUntil: "load", timeout: 120_000 }).catch(() => null);
      await warm.close();
    }
    for (const screen of SCREENS) {
      if (ONLY.length && !ONLY.includes(screen.id)) continue;
      for (const [sizeName, viewport] of Object.entries(SIZES)) {
        for (const scheme of SCHEMES) {
          for (const lang of LANGS) {
            if (COMBOS && !COMBOS.includes(`${scheme}-${lang}`)) continue;
            const name = `${screen.id}-${sizeName}-${scheme}-${lang}`;
            const context = await browser.newContext({ ignoreHTTPSErrors: true, viewport, deviceScaleFactor: 1, colorScheme: scheme, reducedMotion: "reduce", locale: lang === "te" ? "te-IN" : lang === "kn" ? "kn-IN" : "en-IN", timezoneId: "Asia/Kolkata", isMobile: sizeName === "phone", hasTouch: sizeName === "phone" });
            // the plush owlet (job CI) is drawn as its still picture: its layer files are refused, so the owl never starts to move and a picture cannot differ from run to run
            await context.route(/\/owl\/v\d+\/[a-z_]+\/owlet-(head|body|beak|wing-left|wing-right)-(512|1024)\.webp/, (route) => route.abort());
            await context.addCookies([
              { name: "sme_consent", value: "1.a0", url: WEB_URL },
              { name: "sme_lang", value: lang, url: WEB_URL },
              ...(screen.signedIn ? [{ name: "sb-127-auth-token", value: cookieValue, url: WEB_URL }] : []),
            ]);
            if (screen.voice) {
              await context.addInitScript(FAKE_VOICE(screen.voice === "error"));
              await context.grantPermissions(["microphone"]).catch(() => null);
            }
            const page = await context.newPage();
            await page.clock.setFixedTime(FIXED_NOW);
            if (process.env.VISUAL_PERF) {
              await page.addInitScript(PERF_INIT);
              if (viewport.width <= 500) {
                const cdp = await context.newCDPSession(page);
                await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
                await cdp.send("Network.enable");
                await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: (1.6 * 1024 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 });
              }
            }
            const consoleErrors = [];
            page.on("pageerror", (e) => consoleErrors.push(String(e).slice(0, 160)));
            let status = 0;
            try {
              const res = await page.goto(`${WEB_URL}${screen.path}`, { waitUntil: "networkidle", timeout: 60_000 });
              status = res?.status() ?? 0;
              await page.evaluate(() => document.fonts.ready);
              await page.waitForTimeout(250);
              if (process.env.VISUAL_PERF) {
                await page.waitForTimeout(2500);
                console.log(`PERF ${JSON.stringify({ screen: name, ...(await page.evaluate(() => window.__perf())) })}`);
              }
              if (process.env.VISUAL_BAR) { // the top bar's geometry (29 Dec 2026): is everything inside the window, is a word cut, can search and bell be reached
                await page.waitForTimeout(1200);
                console.log(`BAR ${JSON.stringify({ screen: name, ...(await page.evaluate(() => {
                  const vw = document.documentElement.clientWidth; const h = document.querySelector("header[data-scrolled]"); if (!h) return { error: "no header" };
                  const R = (el) => { const r = el.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right)]; };
                  const right = h.querySelector(":scope > div.ml-auto"); const label = (e) => (e.hasAttribute("data-live-bar") ? "livebar" : e.getAttribute("data-top") || e.getAttribute("aria-label") || e.tagName.toLowerCase()).slice(0, 14);
                  const kids = right ? [...right.children].filter((e) => e.getBoundingClientRect().width > 0).map((e) => `${label(e)}:${R(e).join("-")}`) : [];
                  const search = h.querySelector('[data-top="search"]'); const bar = h.querySelector("[data-live-bar]");
                  const cut = bar ? [...bar.querySelectorAll("a, b, span")].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => (e.textContent || "").trim().slice(0, 20)) : [];
                  const last = right && right.lastElementChild ? R(right.lastElementChild) : null;
                  return { vw, pageOverflowX: document.documentElement.scrollWidth - vw, headerOverflowX: h.scrollWidth - h.clientWidth, search: search ? R(search).join("-") : null, bar: bar ? R(bar).join("-") : null, barText: bar ? (bar.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60) : null, cut, accountEdge: last ? last[1] : null, accountInside: last ? last[1] <= vw : null, rightKids: kids };
                })) })}`);
              }
              if (typeof screen.prep === "string" && screen.prep.startsWith("src:")) {
                const card = page.locator(`[data-card="${screen.prep.slice(4)}"]`).first();
                await card.scrollIntoViewIfNeeded().catch(() => null);
                await page.evaluate(() => window.scrollBy(0, -80));
                await page.waitForTimeout(300);
              }
              if (screen.prep === "correct") {
                await page.locator('[data-part="call-correct-open"]').first().click().catch(() => null);
                await page.waitForTimeout(400);
                await page.locator('[data-part="call-correct"]').first().scrollIntoViewIfNeeded().catch(() => null);
              }
              if (screen.prep === "edit") {
                if (screen.id === "field-outbox") await page.getByText(/Waiting for you|మీ కోసం/).first().click().catch(() => null);
                if (screen.id === "field-needs") await page.getByText(/Reply to|కు జవాబు/).first().click().catch(() => null);
                await page.waitForTimeout(500);
                const edit = page.getByRole("button", { name: /^(Edit|మార్చండి)$/ }).first();
                await edit.scrollIntoViewIfNeeded().catch(() => null);
                await edit.click().catch(() => null);
                await page.waitForTimeout(400);
                await page.locator('textarea[id$="-edit"]').first().scrollIntoViewIfNeeded().catch(() => null);
              }
              if (screen.prep === "evidence") {
                await page.locator("#evidence-snippet").scrollIntoViewIfNeeded().catch(() => null);
              }
              if (process.env.VISUAL_TEXT_DIR && !screen.wizard) {
                // the words a person sees on this screen, one line each (the Telugu review lists are made from these)
                const dir = process.env.VISUAL_TEXT_DIR;
                mkdirSync(dir, { recursive: true });
                writeFileSync(path.join(dir, `${name}.txt`), (await page.evaluate(() => document.body.innerText)).split("\n").map((l) => l.trim()).filter(Boolean).join("\n"));
              }
              if (screen.wizard) {
                // press Next as many times as the step needs (the wizard has no address per step)
                for (let i = 0; i < screen.wizard; i++) {
                  await page.getByRole("button", { name: /^(Next|తరువాత|Skip for now|ప్రస్తుతానికి వదిలేయండి)$/ }).last().click().catch(() => null);
                  await page.waitForTimeout(350);
                }
                if (process.env.VISUAL_TEXT_DIR) {
                  mkdirSync(process.env.VISUAL_TEXT_DIR, { recursive: true });
                  writeFileSync(path.join(process.env.VISUAL_TEXT_DIR, `${name}.txt`), (await page.evaluate(() => document.body.innerText)).split("\n").map((l) => l.trim()).filter(Boolean).join("\n"));
                }
              }
              if (screen.prep?.startsWith("tc:")) {
                const step = screen.prep.slice(3);
                await page.locator("#tc-to").selectOption({ index: 0 });
                await page.locator("#tc-goal").fill(step === "bad" ? "Ring me on 98480 22338 to talk about silk" : "Ask if they would like to visit the shop on Saturday to see the new silk sarees.");
                await page.locator('[data-part="test-call-check"]').click();
                await page.waitForTimeout(400);
                if (step === "refused") {
                  await page.locator('[data-part="test-call-place"]').click();
                  await page.locator('[data-part="test-call-refused"]').waitFor({ timeout: 10_000 }).catch(() => null);
                  await page.waitForTimeout(400);
                }
                await page.locator(step === "sure" ? '[data-part="test-call-sure"]' : step === "refused" ? '[data-part="test-call-refused"]' : "#tc-goal").first().scrollIntoViewIfNeeded().catch(() => null);
                if (step !== "bad") await page.evaluate(() => window.scrollBy(0, -110)); // the top bar must not cover the first line of the box
              }
              if (screen.prep === "invite") {
                await page.getByRole("button", { name: /^(Make an invitation code|ఆహ్వాన కోడ్ చేయండి)$/ }).first().click().catch(() => null);
                await page.waitForTimeout(800);
                await page.locator('[data-team="invite"]').first().scrollIntoViewIfNeeded().catch(() => null);
              }
              if (screen.prep === "err-calls") {
                await page.getByText(/Kiran Silks/).first().scrollIntoViewIfNeeded().catch(() => null);
                await page.evaluate(() => window.scrollBy(0, 120));
                await page.waitForTimeout(500);
              }
              if (screen.prep === "err-join") {
                await page.locator('[data-join] input').first().fill("K7M2-0000-0000-0000-0000");
                await page.locator('[data-join] button[type="submit"]').first().click();
                await page.waitForTimeout(1200);
                await page.locator('[data-join] [role="alert"]').first().scrollIntoViewIfNeeded().catch(() => null);
              }
              if (screen.prep === "remake") {
                // the menu's width is watched in the page itself (every 20 ms) from the press until 4 s after it
                await page.evaluate(() => {
                  window.__menuWidths = new Set();
                  const t = setInterval(() => window.__menuWidths.add(Math.round(document.querySelector("aside")?.getBoundingClientRect().width ?? -1)), 20);
                  setTimeout(() => clearInterval(t), 4500);
                });
                await page.locator('[data-part="again"]').first().click().catch(() => null);
                await page.waitForTimeout(4600);
                console.log(`remake ${sizeName}: menu widths seen = ${(await page.evaluate(() => [...window.__menuWidths])).join(", ")} px`);
              }
              if (screen.prep === "about") {
                await page.getByText(/^(Knowledge|జ్ఞానం)$/).first().click().catch(() => null);
                await page.waitForTimeout(500);
                await page.locator("#ctx-notes").scrollIntoViewIfNeeded().catch(() => null);
              }
              if (screen.prep === "contact") {
                await page.getByRole("button", { name: /WhatsApp/ }).first().click();
                await page.waitForTimeout(500);
                await page.locator("#contact-text").scrollIntoViewIfNeeded();
              }
              if (screen.prep === "palette-listening") {
                await page.keyboard.press("Control+k");
                await page.waitForTimeout(500);
                await page.locator('[data-palette] [data-part="mic"]').first().click().catch(() => null);
                await page.waitForTimeout(900);
              }
              if (screen.prep === "palette-addlead") {
                await page.keyboard.press("Control+k");
                await page.waitForTimeout(500);
                await page.keyboard.type(lang === "te" ? "లీడ్" : "add a lead", { delay: 30 });
                await page.waitForTimeout(500);
              }
              if (screen.prep?.startsWith("addlead:")) {
                const steps = Number(screen.prep.slice(8));
                await page.waitForTimeout(600);
                await page.locator("#li-phone").fill("90000 00001");
                await page.locator("#li-who").fill(lang === "te" ? "రవి" : "Ravi");
                await page.locator("#li-note").fill(lang === "te" ? "పెళ్లి చీరల గురించి అడిగారు" : "asked about wedding sarees");
                if (steps === 1) await page.locator("#li-note").focus();
                const press = async (names) => {
                  await page.getByRole("button", { name: names }).first().click().catch(() => null);
                  await page.waitForTimeout(900);
                };
                if (steps >= 2) await press(/^(Check this lead|ఈ లీడ్‌ని చూడండి)$/);
                if (steps >= 3) await press(/^(See what will happen|ఏం జరుగుతుందో చూడండి)$/);
                if (steps >= 4) await press(/^(Add this lead|ఈ లీడ్‌ని జోడించండి)$/);
              }
              if (screen.prep === "chat-profile") {
                await page.click('[data-part="chat-profile-open"]').catch(() => {});
                await page.waitForTimeout(400);
              }
              if (screen.prep === "chat-search") {
                await page.click('[data-part="chat-search-open"]').catch(() => {});
                await page.keyboard.type("red");
                await page.waitForTimeout(400);
              }
              if (screen.prep === "chat-fill") {
                // the box's bottom edge must be within 16 px of the card's bottom, however short the chat is (planner point 1, 28 Dec 2026)
                const gap = await page.evaluate(() => {
                  const card = document.querySelector('[data-part="chat-grid"]');
                  const form = document.querySelector('[data-part="composer"]');
                  const pane = document.querySelector('[data-chat="conversation"]');
                  if (!card || !form) return null;
                  return { gap: Math.round(card.getBoundingClientRect().bottom - form.getBoundingClientRect().bottom), card: Math.round(card.getBoundingClientRect().height), section: Math.round(pane?.getBoundingClientRect().height ?? -1) };
                });
                console.log(`chat-fill ${screen.id} ${sizeName}: ${JSON.stringify(gap)}`);
                if (!gap || gap.gap > 16 || gap.gap < -400) { process.exitCode = 1; console.log(`FAIL ${screen.id}: the box is ${gap?.gap}px above the card's bottom`); }
              }
              if (screen.prep === "cat-select" || screen.prep === "cat-send") {
                await page.getByRole("button", { name: "Select", exact: true }).click();
                const boxes = page.locator('[data-part="pick"] input[type="checkbox"]:not([disabled])');
                for (let i = 0; i < 3; i++) await boxes.nth(i).check({ force: true });
                if (screen.prep === "cat-send") {
                  await page.getByRole("button", { name: "Send to a customer" }).click();
                  await page.locator("#sendmany-find").fill("Ravi");
                  await page.getByText("Ravi Kumar").first().click({ timeout: 8000 }).catch(() => {});
                  await page.waitForTimeout(600);
                }
                await page.waitForTimeout(300);
              }
              if (screen.prep === "cat-manage") {
                await page.getByRole("button", { name: /categories/i }).click();
                await page.getByRole("dialog").waitFor({ timeout: 15000 });
                await page.waitForTimeout(300);
              }
              if (screen.prep === "cat-put") {
                await page.getByRole("button", { name: "Select", exact: true }).click({ timeout: 10000 }).catch(async () => console.log(`cat-put: no Select button; buttons: ${JSON.stringify((await page.locator("button").allInnerTexts()).slice(0, 40))}`));
                const boxes = page.locator('[data-part="pick"] input[type="checkbox"]:not([disabled])');
                await boxes.first().waitFor({ state: "attached", timeout: 15000 });
                for (let i = 0; i < 2; i++) { await boxes.nth(i).evaluate((el) => el.click()); await page.waitForTimeout(150); }
                const putBtn = page.locator('[data-part="select-put"]');
                await putBtn.waitFor({ state: "attached", timeout: 15000 }).catch(async () => console.log(`cat-put: no Put button; bar text: ${JSON.stringify(await page.locator('[data-part="select-bar"]').innerText().catch(() => "no bar"))}`));
                await putBtn.click({ timeout: 8000, force: true });
                await page.waitForTimeout(300);
              }
              if (screen.prep === "chat-long") {
                // a 25 line text pasted into the reply box: it grows to 40 % of the window, then scrolls inside (planner point 8)
                const box = page.locator("textarea").first();
                await box.fill(Array.from({ length: 25 }, (_, i) => `Line ${i + 1} of a long reply to the customer`).join("\n"));
                await box.focus();
                const m = await page.evaluate(() => { const t = document.querySelector("textarea"); const f = document.querySelector('[data-part="composer"]'); const card = document.querySelector('[data-part="chat-grid"]'); return t ? { height: Math.round(t.getBoundingClientRect().height), scroll: t.scrollHeight, overflowY: getComputedStyle(t).overflowY, style: t.getAttribute("style"), window: window.innerHeight, formBottom: f ? Math.round(f.getBoundingClientRect().bottom) : null, cardBottom: card ? Math.round(card.getBoundingClientRect().bottom) : null } : null; });
                console.log(`chat-long ${sizeName}: ${JSON.stringify(m)}`);
                const rules = await page.evaluate(() => {
                  const t = document.querySelector("textarea");
                  const out = [];
                  const walk = (list) => { for (const r of list) { if (r.cssRules && !r.selectorText) walk(r.cssRules); else if (r.selectorText && t && t.matches(r.selectorText) && /overflow/.test(r.cssText)) out.push(r.cssText.slice(0, 220)); } };
                  for (const sh of document.styleSheets) { try { walk(sh.cssRules); } catch { /* cross origin */ } }
                  return out;
                });
                console.log(`chat-long ${sizeName}: rules ${JSON.stringify(rules)}`);
                await box.evaluate((t) => { t.scrollTop = 0; });
                await page.mouse.move(400, 400);
                await box.hover();
                await page.mouse.wheel(0, 120);
                await page.waitForTimeout(500);
                const behind = await page.evaluate(() => Math.round(document.querySelector('[data-part="chat-column"]')?.scrollTop ?? -1));
                console.log(`chat-long ${sizeName}: the chat behind scrolled ${behind}px`);
                const top = await box.evaluate((t) => Math.round(t.scrollTop));
                console.log(`chat-long ${sizeName}: wheel scrolled the box by ${top}px`);
              }
              if (screen.prep === "perf-tip") {
                // the hover box of the "People who asked and visits" chart at its right edge (planner point 12, 28 Dec 2026)
                await page.getByText("See more", { exact: false }).first().click({ timeout: 5000 }).catch((e) => console.log("see-more click failed: " + String(e).slice(0, 120)));
                await page.waitForTimeout(800);
                const svg = page.locator('[data-chart="enquiries"] svg').first();
                await svg.scrollIntoViewIfNeeded();
                const bb = await svg.boundingBox();
                if (bb) await page.mouse.move(bb.x + bb.width - 14, bb.y + 60);
                await page.waitForTimeout(400);
                const tip = await page.evaluate(() => { const g = document.querySelector('[data-part="chart-tip"]'); const r = g?.querySelector("rect"); return r ? { fill: getComputedStyle(r).fill, text: getComputedStyle(g.querySelector("text")).fill } : null; });
                console.log(`perf-tip ${sizeName}: ${JSON.stringify(tip)}`);
              }
              if (typeof screen.prep === "string" && screen.prep.startsWith("gst:")) {
                // the shop's one GST question (28 Dec 2026): 12.25 refused in words, or the preview with the box for answers already given
                if (screen.prep === "gst:refused") {
                  await page.getByLabel("No, GST is added on top").check();
                  await page.getByLabel("GST rate").fill("12.25");
                } else await page.getByLabel("Yes, GST is included in my prices").check();
                await page.getByRole("button", { name: "See what it will change" }).click();
                await page.waitForTimeout(800);
                await page.locator("#gst").scrollIntoViewIfNeeded();
              }
              if (screen.prep === "chat-expand") {
                await page.click('[data-part="chat-expand"]').catch(() => {});
                await page.waitForTimeout(400);
              }
              if (screen.id.startsWith("chats")) {
                // the pictures of the chat page without the lane's pop-up and the live-call bar on top
                await page.evaluate(() => {
                  for (const text of ["Get a notification when a call starts", "is on a call with"]) {
                    const hit = [...document.querySelectorAll("div, section, aside")].filter((e) => (e.textContent ?? "").includes(text)).pop();
                    let el = hit;
                    while (el && el !== document.body && !["fixed", "absolute", "sticky"].includes(getComputedStyle(el).position)) el = el.parentElement;
                    if (el && el !== document.body) el.remove();
                  }
                });
              }
              if (screen.prep === "palette") {
                await page.keyboard.press("Control+k");
                await page.waitForTimeout(500);
              }
              if (screen.voice) {
                await page.waitForTimeout(600); // (the microphone is a chunk of its own: it arrives a moment after the page)
                await prepareVoice(page, screen.voice);
              }
              // the sidebar scrolls its current row into view when the menu's data arrives, and where it ends depends on which data came first: from the top again, then the same "nearest" scroll the app does, so a picture is the same every run
              await page.evaluate(() => {
                const box = document.querySelector("aside nav");
                if (!box) return;
                box.scrollTop = 0;
                box.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest" });
              });
              // --full (review pictures only, never with --update): the whole page, not the first screen
              // --icons (owner, 27 Dec 2026: the Today send arrow was drawn as a dot): an icon inside a button or a link must be DRAWN at the size its class asks for (size-N / w-N, in 4 px steps). A squeezed icon is a problem.
              if (flag("icons")) {
                const squeezed = await page.evaluate(() =>
                  [...document.querySelectorAll("button svg, a svg, [role='button'] svg")]
                    .map((svg) => {
                      const m = /(?:^|\s)(?:size|w)-(\d+(?:\.\d+)?)(?:!|\s|$)/.exec(svg.getAttribute("class") ?? "");
                      const want = m ? Number(m[1]) * 4 : 0;
                      const box = svg.getBoundingClientRect();
                      const host = svg.closest("button, a, [role='button']");
                      const visible = box.width > 0 && getComputedStyle(svg).visibility !== "hidden" && host && host.getBoundingClientRect().width > 0;
                      return visible && want >= 12 && box.width < want * 0.8 ? `${host.getAttribute("data-part") ?? host.getAttribute("aria-label") ?? host.tagName}: ${box.width.toFixed(1)} of ${want}px` : null;
                    })
                    .filter(Boolean),
                );
                if (squeezed.length) {
                  failed += 1;
                  rows.push(`ICON     ${name}: drawn smaller than asked: ${[...new Set(squeezed)].slice(0, 8).join(" | ")}`);
                }
              }
              const shot = await page.screenshot({ type: "jpeg", quality: 70, animations: "disabled", caret: "hide", fullPage: flag("full") && !UPDATE });
              const file = path.join(BASELINES, `${name}.jpg`);
              if (UPDATE) {
                writeFileSync(file, shot);
                rows.push(`updated  ${name}${status === 200 ? "" : `  (HTTP ${status})`}`);
              } else if (!existsSync(file)) {
                failed += 1;
                writeFileSync(path.join(OUT, `${name}.actual.jpg`), shot);
                rows.push(`MISSING  ${name}: no baseline for ${PLATFORM} (run with --update)`);
              } else {
                const result = await compare(judge, dataUrl(readFileSync(file)), dataUrl(shot));
                if (result.share > MAX_SHARE) {
                  failed += 1;
                  writeFileSync(path.join(OUT, `${name}.actual.jpg`), shot);
                  if (result.diff) writeFileSync(path.join(OUT, `${name}.diff.png`), Buffer.from(result.diff.split(",")[1], "base64"));
                  rows.push(`CHANGED  ${name}: ${result.sizeDiffers ? `size ${result.sizeDiffers}` : `${(result.share * 100).toFixed(2)}% of the pixels differ`} (see ${path.relative(process.cwd(), OUT)})`);
                } else rows.push(`same     ${name}  (${(result.share * 100).toFixed(3)}%)`);
              }
              if (status !== 200) rows.push(`  note: ${name} answered HTTP ${status}`);
              if (consoleErrors.length) rows.push(`  note: ${name} page errors: ${consoleErrors.join(" | ")}`);
            } catch (error) {
              failed += 1;
              rows.push(`ERROR    ${name}: ${String(error.message).split("\n")[0]}`);
            }
            await context.close();
          }
        }
      }
    }
    await browser.close();
    console.log(rows.join("\n"));
    if (standIn.misses.size) {
      console.log(`\nvisual: the stand-in had no fixture for:\n  ${[...standIn.misses].sort().join("\n  ")}`);
      if (!UPDATE) failed += 1;
    }
    if (flag("verbose")) console.log(`\n--- stand-in requests ---\n${[...new Set(standIn.hits)].join("\n")}\n--- web log (tail) ---\n${webLog.slice(-3000)}`);
    console.log(`\nvisual: ${rows.filter((r) => /^(same|updated)/.test(r)).length} ${UPDATE ? "written" : "same"}, ${failed} problem(s) on ${PLATFORM}`);
  } catch (error) {
    console.error(`visual: ${error.message}\n--- web log (tail) ---\n${webLog.slice(-1500)}`);
    failed += 1;
  } finally {
    await stop();
  }
  process.exit(failed ? 1 : 0);
}

main();
