import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(path.resolve(import.meta.dirname, "ds.css"), "utf8");
const at = css.indexOf("SHORT SCREENS (owner, 30 Dec 2026)");
const block = css.slice(at);

describe("the side menu on a short laptop screen (30 Dec 2026)", () => {
  it("is tighter only from 1024px wide and up to 900px high, in the same layer as the desktop density and after it", () => {
    expect(at).toBeGreaterThan(css.indexOf("DESKTOP DENSITY (owner"));
    expect(block).toContain("@layer theme {");
    expect(block).toContain("@media (min-width: 1024px) and (max-height: 900px)");
    expect(block).not.toContain("max-width");
  });
  it("keeps a row at least 32px high, so a click with a mouse stays comfortable", () => {
    const row = block.match(/\[data-nav-row\] \{ min-height: (\d+)px !important/);
    expect(Number(row?.[1])).toBeGreaterThanOrEqual(32);
  });
  it("is scoped to the app frame's menu with the design on and touches no colour", () => {
    for (const l of block.split("\n").filter((x) => x.trim().startsWith("[data-ui"))) expect(l.trim().startsWith('[data-ui="v2"][data-ds="6"] [data-frame="app"] > aside')).toBe(true);
    expect(block).not.toMatch(/(^|[;{\s])(color|background|border-color|outline|box-shadow):/m);
  });
});
