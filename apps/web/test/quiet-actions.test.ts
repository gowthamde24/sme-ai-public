import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

import { linkQuiet, quietBtn } from "@/components/v2/site/ui";

import allowed from "./quiet-actions-allowlist.json";

/**
 * An action that stands alone ("Not a customer", "Open customer", "Add credits", "Change", "See all", "Undo", "Try again") is a quiet BUTTON (`quietButton` in components/v2/app/ui.ts),
 * never an underlined word (owner, 26 Dec 2026). Only a link inside a sentence stays underlined (`inlineLink`). This test fails when a Link, a or button with a standalone look
 * (inline-flex or a 36-48 px height) is drawn underlined again. The allowlist is the files not converted yet: it may only get SHORTER (a file that no longer has the problem must leave it) and is empty after B2.
 */
const ROOT = join(__dirname, "..");
const EL = /<(Link|a|button)\b(?:[^>]|=>)*?className=(?:"([^"]*)"|\{`([^`]*)`\})/gs;
const UNDER = /(?<![:\w-])underline\b/;
const ALONE = /min-h-(9|10|11|12)\b|inline-flex/;
/** Small status words inside a band or a notice, not actions on their own row (reasoned, three only): the Today band's "not answering" status link, the 'mispronounced' hint (xs), the notice bar's close. */
const EXEMPT = new Set(["components/v2/app/today/v6/TodayBand.tsx", "components/v2/app/today/ask/Mispronounced.tsx", "components/v2/notices/NoticeBar.tsx"]);
/** Actions that are plain coloured text without an underline are caught by their WORDS: each of these keys, drawn in a Link, a or button, must sit in an element that uses `quietButton` (or the chip look). */
const ACTION_WORDS = ["nav.link.topup", "chats6.card.open", "chats6.composer.ask", "outbox.clear", "calls6.act.customer", "today.seeall.plain", "apierr.retry", "problem.retry"];

function walk(dir: string, out: string[]): string[] {
  for (const name of readdirSync(dir)) {
    if (name === "node_modules" || name === ".next") continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else if (p.endsWith(".tsx") && !p.includes(".test.")) out.push(p);
  }
  return out;
}

describe("actions are buttons, not underlined words (owner, 26 Dec 2026)", () => {
  const found: Record<string, number> = {};
  for (const f of [...walk(join(ROOT, "app"), []), ...walk(join(ROOT, "components"), [])]) {
    const src = readFileSync(f, "utf8");
    let n = 0;
    for (const m of src.matchAll(EL)) {
      const cls = m[2] ?? m[3] ?? "";
      if (UNDER.test(cls) && ALONE.test(cls)) n += 1;
    }
    if (n > 0 && !EXEMPT.has(relative(ROOT, f))) found[relative(ROOT, f)] = n;
  }
  it("no file outside the allowlist draws a standalone action underlined", () => {
    const fresh = Object.entries(found).filter(([f, n]) => n > ((allowed as Record<string, number>)[f] ?? 0));
    expect(fresh, "use `quietButton` from components/v2/app/ui.ts for an action; `inlineLink` only inside a sentence").toEqual([]);
  });
  /*
   * Why "Done" on Today slipped through (owner, 27 Dec 2026): its classes were a button's, but a rule in design/ds.css (`.row-quiet`) took the border away and underlined it, and this test read only the class names. So the design's own CSS is read too:
   * no rule may underline a button, a row's action, or a link by its colour class.
   */
  it("no rule of the app's design CSS turns an action into underlined text", () => {
    const css = readFileSync(join(ROOT, "design/ds.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
    const bad = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(([, sel, body]) => /text-decoration(-line)?:\s*underline/.test(body) && /\.row-|data-action|button|role=.?button|a\.text-|\.fact-act/.test(sel) && !/:hover/.test(sel)).map(([, sel]) => sel.trim());
    expect(bad).toEqual([]);
    expect(css).not.toMatch(/\.row-quiet[^{}]*\{[^}]*border:\s*0/);
  });
  it("on Today, its jobs and the Outbox a standalone action is not coloured text that underlines on hover, and no button is underlined at any size", () => {
    const bad: string[] = [];
    for (const dir of ["today", "jobs", "outbox"])
      for (const f of walk(join(ROOT, "components/v2/app", dir), [])) {
        if (EXEMPT.has(relative(ROOT, f))) continue;
        for (const m of readFileSync(f, "utf8").matchAll(EL)) {
          const cls = m[2] ?? m[3] ?? "";
          if ((/hover:underline/.test(cls) && ALONE.test(cls)) || (m[1] === "button" && UNDER.test(cls))) bad.push(`${relative(ROOT, f)}: ${cls.slice(0, 80)}`);
        }
      }
    expect(bad).toEqual([]);
  });
  it("the allowlist only shrinks: a file that was converted must leave it", () => {
    const stale = Object.entries(allowed as Record<string, number>).filter(([f, n]) => (found[f] ?? 0) < n);
    expect(stale, "remove these files (or lower their count) in test/quiet-actions-allowlist.json").toEqual([]);
  });
  it("known action words are never drawn as plain text links: they sit in a quietButton or a chip", () => {
    const bad: string[] = [];
    for (const f of [...walk(join(ROOT, "app"), []), ...walk(join(ROOT, "components"), [])]) {
      const src = readFileSync(f, "utf8");
      for (const key of ACTION_WORDS) {
        let at = src.indexOf(`"${key}"`);
        while (at >= 0) {
          const open = Math.max(src.lastIndexOf("<Link", at), src.lastIndexOf("<a ", at), src.lastIndexOf("<button", at));
          const close = src.lastIndexOf("</", at);
          if (open >= 0 && open > close && !/quietButton|data-chip|\bborder border-|className=\{(b2|button|secondary)\}/.test(src.slice(open, at))) bad.push(`${relative(ROOT, f)}: ${key}`);
          at = src.indexOf(`"${key}"`, at + 1);
        }
      }
    }
    expect(bad, "an action is a quiet button: use `quietButton` from components/v2/app/ui.ts").toEqual([]);
  });
  it("the website's shared quiet action (linkQuiet) is the quiet button, not a coloured word", () => {
    expect(linkQuiet).toBe(quietBtn);
    expect(quietBtn).toMatch(/border/);
    expect(quietBtn).not.toMatch(/(?<!no-)underline/);
  });
});
