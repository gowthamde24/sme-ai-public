import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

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
    if (n > 0) found[relative(ROOT, f)] = n;
  }
  it("no file outside the allowlist draws a standalone action underlined", () => {
    const fresh = Object.entries(found).filter(([f, n]) => n > ((allowed as Record<string, number>)[f] ?? 0));
    expect(fresh, "use `quietButton` from components/v2/app/ui.ts for an action; `inlineLink` only inside a sentence").toEqual([]);
  });
  it("the allowlist only shrinks: a file that was converted must leave it", () => {
    const stale = Object.entries(allowed as Record<string, number>).filter(([f, n]) => (found[f] ?? 0) < n);
    expect(stale, "remove these files (or lower their count) in test/quiet-actions-allowlist.json").toEqual([]);
  });
});
