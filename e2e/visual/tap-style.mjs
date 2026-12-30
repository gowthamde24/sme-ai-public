// A tapped menu row LOOKS current at once, proved by computed styles (job fast-taps, review of f2616e11d): the stylesheet's rules must beat Tailwind's layered !important utilities, and the attribute alone proves nothing.
//
//   node e2e/visual/tap-style.mjs [--no-build] [--out DIR]       exit code 1 when a check fails
//
// Every request of the router (`_rsc`, the prefetches too) is held for 1.5 s, so the tap is still on its way while the styles are read (the page is not tapped until it is up, but before the prefetches have come back). Phone (390 px): a bottom-bar tab, then a row of the More sheet; desktop (1280 px): a row of the side menu; light and dark. In each case the
// tapped item has the brand colour and the one that was current has not; one picture each goes to DIR (default /Volumes/Stack19/stack19/v2-overnight/shots-tap).
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

import { PACKS, TENANT, WEB_DIR, WEB_URL, sessionCookieValue, startApp, usePack } from "./shell-env.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(WEB_DIR, "node_modules", "playwright-core"));
const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const OUT = path.resolve(arg("out", "/Volumes/Stack19/stack19/v2-overnight/shots-tap"));
mkdirSync(OUT, { recursive: true });
const BASE = `/app/tenants/${TENANT}`;
const fails = [];
const app = await startApp({ build: !process.argv.includes("--no-build"), log: "tap-style", env: { DESIGN_V6: "1", APP_V4: "1", CALLS_OPEN: "1", JOBS: "1", TEACH_SCREENS: "1", FILTERS_OPEN: "1", CALLS_PANEL: "", TODAY_V5: "1" } });
const browser = await chromium.launch({ executablePath: process.env.VISUAL_CHROME || undefined });

/** The colours of the brand text and of the muted text as the page resolves them, and the computed look of one element. */
const reads = (page) =>
  page.evaluate(() => {
    const scope = document.querySelector('[data-ui="v2"]') ?? document.body;
    const probe = (css) => {
      const e = document.createElement("i");
      e.style.cssText = css;
      scope.append(e);
      const v = getComputedStyle(e);
      const r = { color: v.color, backgroundColor: v.backgroundColor };
      e.remove();
      return r;
    };
    return { brand: probe("color: var(--v2-brand-text)").color, muted: probe("color: var(--v2-muted)").color, ink: probe("color: var(--v2-ink)").color, brandBg: probe("background-color: color-mix(in oklab, var(--v2-brand) 10%, transparent)").backgroundColor };
  });
const look = (el) => el.evaluate((e) => { const v = getComputedStyle(e); return { color: v.color, backgroundColor: v.backgroundColor, fontWeight: Number(v.fontWeight), boxShadow: v.boxShadow }; });
const waitPending = async (page) => {
  await page.waitForFunction(() => document.documentElement.hasAttribute("data-tapping"), null, { timeout: 5000 });
  await page.waitForTimeout(450); // (the rows ease their colours over 150 ms: read them when they have arrived; the move is held for 1.5 s)
  if (!(await page.evaluate(() => document.documentElement.hasAttribute("data-tapping")))) throw new Error("the tap was no longer pending when the styles were read");
};


/** After the move has landed: the mark is gone and exactly one item looks current (the brand colour). */
async function settled(page, c, selector, label) {
  await page.waitForFunction(() => !document.documentElement.hasAttribute("data-tapping"), null, { timeout: 15_000 }).catch(() => fails.push(`${label}: data-tapping is still on 15 s after the tap`));
  await page.waitForTimeout(400);
  const left = await page.evaluate(() => document.querySelectorAll("[data-tapped]").length + (document.documentElement.hasAttribute("data-tap-more") ? 1 : 0));
  if (left) fails.push(`${label}: a tap mark is left after arrival`);
  const lit = await page.evaluate(({ sel, brand }) => [...document.querySelectorAll(sel)].filter((e) => e.getClientRects().length && getComputedStyle(e).color === brand).length, { sel: selector, brand: c.brand });
  if (lit !== 1) fails.push(`${label}: ${lit} items look current after arrival (expected exactly one)`);
}

try {
  usePack(PACKS[0]);
  for (const theme of ["light", "dark"]) {
    const ctxOf = async (viewport, touch) => {
      const ctx = await browser.newContext({ viewport, hasTouch: touch, ignoreHTTPSErrors: true, colorScheme: theme, timezoneId: "Asia/Kolkata" });
      await ctx.addCookies([{ name: "sme_consent", value: "1.a0", url: WEB_URL }, { name: "sme_lang", value: "en", url: WEB_URL }, { name: "sme_theme", value: theme, url: WEB_URL }, { name: "sb-127-auth-token", value: sessionCookieValue(), url: WEB_URL }]);
      return ctx;
    };
    const ready = async (page, sel) => {
      await page.route(/[?&]_rsc=/, async (route) => {
        await new Promise((r) => setTimeout(r, 1500));
        await route.continue().catch(() => null);
      });
      await page.goto(`${WEB_URL}${BASE}`, { waitUntil: "domcontentloaded", timeout: 90_000 });
      await page.waitForSelector(sel, { state: "visible", timeout: 60_000 });
      await page.waitForTimeout(1500); // (the page is up and the small marker module has come; the held prefetches have not)
    };

    // --- phone: a bar tab
    {
      const ctx = await ctxOf({ width: 390, height: 844 }, true);
      const page = await ctx.newPage();
      await ready(page, '[data-bar-tab="more"]');
      const c = await reads(page);
      const old = page.locator('a[data-bar-tab][aria-current="page"]').first();
      const next = page.locator('a[data-bar-tab]:not([aria-current])').first();
      if (!(await old.count()) || !(await next.count())) fails.push(`${theme} phone: no current bar tab or no other tab`);
      else {
        const before = await look(old);
        if (before.color !== c.brand) fails.push(`${theme} phone: the current tab is not brand-coloured before the tap (${before.color} vs ${c.brand})`);
        await next.tap();
        await waitPending(page);
        const t = await look(next);
        const o = await look(old);
        if (t.color !== c.brand) fails.push(`${theme} phone: the tapped tab is not brand-coloured while pending (${t.color} vs ${c.brand})`);
        if (o.color === c.brand) fails.push(`${theme} phone: the old tab is still brand-coloured while pending (${o.color})`);
        await page.screenshot({ path: path.join(OUT, `tap-phone-bar-${theme}.png`) });
        await settled(page, c, 'a[data-bar-tab], button[data-bar-tab="more"]', `${theme} phone`);
      }
      await ctx.close();
    }
    // --- phone: a row of the More sheet
    {
      const ctx = await ctxOf({ width: 390, height: 844 }, true);
      const page = await ctx.newPage();
      await ready(page, '[data-bar-tab="more"]');
      const c = await reads(page);
      const old = page.locator('a[data-bar-tab][aria-current="page"]').first();
      await page.locator('[data-bar-tab="more"]').tap();
      await page.waitForSelector("[data-more-sheet]", { timeout: 15_000 });
      const row = page.locator("[data-more-sheet] a[data-nav-row]:not([aria-current])").first();
      await row.tap();
      await waitPending(page);
      const more = await look(page.locator('[data-bar-tab="more"]'));
      const o = await look(old);
      if (more.color !== c.brand) fails.push(`${theme} phone More: the More tab is not brand-coloured while pending (${more.color} vs ${c.brand})`);
      if (o.color === c.brand) fails.push(`${theme} phone More: the old tab is still brand-coloured while pending (${o.color})`);
      await page.screenshot({ path: path.join(OUT, `tap-phone-more-${theme}.png`) });
      await settled(page, c, 'a[data-bar-tab], button[data-bar-tab="more"]', `${theme} phone More`);
      await ctx.close();
    }
    // --- desktop: a row of the side menu
    {
      const ctx = await ctxOf({ width: 1280, height: 800 }, false);
      const page = await ctx.newPage();
      await ready(page, "[data-nav-scroll] a[data-nav-row]");
      const c = await reads(page);
      const old = page.locator('[data-nav-scroll] a[data-nav-row][aria-current="page"]').first();
      const next = page.locator('[data-nav-scroll] a[data-nav-row]:not([aria-current])').nth(2);
      if (!(await old.count())) fails.push(`${theme} desktop: no current row`);
      else {
        const before = await look(old);
        if (before.color !== c.brand) fails.push(`${theme} desktop: the current row is not brand-coloured before the tap (${before.color} vs ${c.brand})`);
        await next.click();
        await waitPending(page);
        const t = await look(next);
        const o = await look(old);
        if (t.color !== c.brand || t.fontWeight < 600) fails.push(`${theme} desktop: the tapped row does not look current while pending (${t.color}, weight ${t.fontWeight})`);
        if (t.backgroundColor !== c.brandBg) fails.push(`${theme} desktop: the tapped row has no brand tint while pending (${t.backgroundColor} vs ${c.brandBg})`);
        if (o.color === c.brand || o.fontWeight >= 600 || o.backgroundColor === c.brandBg) fails.push(`${theme} desktop: the old row still looks current while pending (${o.color}, weight ${o.fontWeight}, ${o.backgroundColor})`);
        await page.screenshot({ path: path.join(OUT, `tap-desktop-${theme}.png`) });
        await settled(page, c, "[data-nav-scroll] a[data-nav-row]", `${theme} desktop`);
      }
      await ctx.close();
    }
  }
} finally {
  await browser.close();
  await app.close();
}
console.log(fails.length ? `FAILED:\n- ${fails.join("\n- ")}` : `TAP STYLE PASSED (pictures in ${OUT})`);
process.exit(fails.length ? 1 : 0);
