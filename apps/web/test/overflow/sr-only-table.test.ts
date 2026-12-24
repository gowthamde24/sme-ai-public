// @vitest-environment node
/**
 * A <table> ignores what sr-only does (1 px high, clipped): a table keeps the height of its rows. On Performance a hidden
 * table made the page 829 px longer, a big white area (owner, 24 Dec 2026). Hide a table by wrapping it: <div className="sr-only"><table>.
 * `max-sm:[&_thead]:sr-only` on a table is fine: the rule applies to the thead (a positioned thead becomes a block), not the table.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const WEB_ROOT = path.resolve(import.meta.dirname, "../..");
const SKIP = new Set(["node_modules", ".next", "coverage", "out", "build", ".git"]);

function walk(dir: string, out: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (SKIP.has(entry)) continue;
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (/\.(tsx|jsx)$/.test(entry)) out.push(full);
  }
  return out;
}

/** A class list that puts sr-only on the element itself (any variant prefix such as max-sm:), not on a child through [&_x]:. */
export const hidesItself = (classes: string): boolean => classes.split(/\s+/).some((c) => /(^|:)sr-only$/.test(c) && !c.includes("[&"));

describe("no <table> is hidden with sr-only on itself", () => {
  it("the rule tells the two cases apart", () => {
    expect(hidesItself("sr-only")).toBe(true);
    expect(hidesItself("w-full max-sm:sr-only")).toBe(true);
    expect(hidesItself("w-full max-sm:[&_thead]:sr-only")).toBe(false);
    expect(hidesItself("not-sr-only")).toBe(false);
  });
  it("in every component and page of apps/web", () => {
    const found: string[] = [];
    for (const file of walk(WEB_ROOT)) {
      if (file.includes(`${path.sep}test${path.sep}overflow${path.sep}`)) continue;
      const src = readFileSync(file, "utf8");
      for (const m of src.matchAll(/<table\b[^>]*?className=(?:"([^"]*)"|\{`([^`]*)`\})/g)) {
        if (hidesItself(m[1] ?? m[2] ?? "")) found.push(`${path.relative(WEB_ROOT, file)}: ${m[0].slice(0, 80)}`);
      }
    }
    expect(found).toEqual([]);
  });
});
