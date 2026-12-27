import { execSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/**
 * An icon inside a fixed-size button must be drawn at its size (owner, 27 Dec 2026: the Today send arrow was a dot because the desktop `.ds-do` rule gave the 44 px button 14 px of padding on each side). The
 * REAL measurement is `node e2e/visual/run.mjs --icons` (it reads the drawn size of every icon in a button or a link in the browser); this test holds the two things that fix it: the CSS rule for icon-only orange
 * buttons and the attribute on every such button.
 */
const ROOT = join(__dirname, "..");
describe("icon-only orange buttons", () => {
  it("design/ds.css gives a .ds-do[data-icon-only] no padding (important, beating the desktop rule) and keeps its icon from shrinking", () => {
    const css = readFileSync(join(ROOT, "design/ds.css"), "utf8");
    expect(css).toMatch(/\.ds-do\[data-icon-only\]\s*\{[^}]*padding:\s*0\s*!important/);
    expect(css).toMatch(/\.ds-do\[data-icon-only\]\s*>\s*svg\s*\{[^}]*flex:\s*none/);
  });
  it("every .ds-do button that is a fixed square (size-NN / p-0) carries data-icon-only", () => {
    const hits = execSync(`git grep -n "ds-do" -- components app ':!*.test.*'`, { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean);
    const squares = hits.filter((l) => /size-\d+!?|\bp-0!?/.test(l.replace(/^[^:]+:\d+:/, "")) && /className="[^"]*ds-do/.test(l));
    expect(squares.length).toBeGreaterThan(0);
    for (const l of squares) expect(l, l.slice(0, 120)).toContain("data-icon-only");
  });
});
