import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

/** The hover box of the charts (Performance, 28 Dec 2026: "the box is black and its text is black"): its colours were defined only inside a Reports wrapper that no page draws any more, so on the Performance page `fill="var(--ds-ch-tip)"` was undefined and an SVG rect and text then fall back to black. The variables are now defined for the whole v6 app and every use has a fallback; its text must read on its background, light and dark. */
const css = readFileSync(join(__dirname, "../../../../design/ds.css"), "utf8");
const charts = readFileSync(join(__dirname, "charts.tsx"), "utf8");

const lum = (hex: string): number => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const contrast = (a: string, b: string): number => {
  const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
};
/** the value of a variable inside the rule whose selector contains `selector` */
const valueIn = (selector: string, name: string): string | null => {
  const at = css.indexOf(selector);
  if (at < 0) return null;
  const end = css.indexOf("}", at);
  return new RegExp(`${name}:\\s*(#[0-9a-fA-F]{6})`).exec(css.slice(at, end))?.[1] ?? null;
};

describe("the chart hover box", () => {
  it("has its colours defined for the whole v6 app, not only inside a Reports wrapper", () => {
    expect(css).not.toMatch(/\[data-part="reports-v6"\]\s*\{\s*--ds-ch-enq-1/);
    expect(valueIn('[data-ui="v2"][data-ds="6"] {\n  --ds-ch-enq-1', "--ds-ch-tip")).not.toBeNull();
  });
  it("shows its text in a colour that differs from its background, light and dark", () => {
    const light = valueIn('[data-ui="v2"][data-ds="6"] {\n  --ds-ch-enq-1', "--ds-ch-tip") as string;
    const lightMut = valueIn('[data-ui="v2"][data-ds="6"] {\n  --ds-ch-enq-1', "--ds-ch-tip-mut") as string;
    const white = valueIn('[data-ui="v2"][data-ds="6"] {\n  --ds-ch-enq-1', "--ds-ch-white") as string;
    const dark = valueIn('[data-ui="v2"][data-ds="6"][data-theme="dark"] {\n  --ds-ch-tip', "--ds-ch-tip") as string;
    for (const bg of [light, dark]) {
      expect(contrast(bg, white)).toBeGreaterThanOrEqual(7);
      expect(contrast(bg, lightMut)).toBeGreaterThanOrEqual(4.5);
    }
  });
  it("never leaves a colour of the box to the browser's default (black): every use has a fallback", () => {
    const uses = charts.match(/var\(--ds-ch-(?:tip|tip-mut|white)[^)]*\)/g) ?? [];
    expect(uses.length).toBeGreaterThan(0);
    for (const u of uses) expect(u).toMatch(/,\s*#[0-9a-fA-F]{6}\)/);
  });
});

describe("the hover box's width", () => {
  it("follows its own words, so a long line is never cut off at the box's edge", () => {
    expect(charts).toMatch(/const tw = Math\.min\(w - 8, Math\.max\(146,/);
    expect(charts).toMatch(/const tw = Math\.min\(w - 8, Math\.max\(128,/);
  });
});
