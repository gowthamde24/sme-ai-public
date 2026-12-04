import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

// Owner bug on staging and production (5 Dec 2026): on a window 900 px tall or less the menu's list was `flex-none` + `overflow-visible` inside a box that clips, so Billing and SETTINGS were cut off and unreachable.
// The rule now, in the source (the real heights are measured in a browser: reports/sidebar-reach-5dec): the rows scroll INSIDE the menu at every height, the foot (Settings, the balance) is pinned below them.
const src = readFileSync(join(process.cwd(), "components/v2/app/SideNav.tsx"), "utf8");
const css = readFileSync(join(process.cwd(), "design/live.css"), "utf8");

describe("the side menu always lets a person reach every row and Settings", () => {
  const nav = src.slice(src.indexOf("<nav ref={navRef}"), src.indexOf(">", src.indexOf("<nav ref={navRef}")));
  it("the list of rows scrolls inside itself at every window height: overflow-y-auto, can shrink, never flex-none or overflow-visible", () => {
    expect(nav).toContain("overflow-y-auto");
    expect(nav).toContain("min-h-0");
    expect(nav).toContain("flex-1");
    expect(nav).not.toMatch(/flex-none|overflow-visible|max-height/);
  });
  it("the whole menu box does not scroll as one any more (no nv-short rule): that scrolled the header away and clipped the foot", () => {
    expect(src).not.toContain("nv-short");
    expect(css).not.toMatch(/\.nv-short\s*\{/);
  });
  it("the foot (Settings, the balance box) is pinned below the list: it never shrinks and sits at the bottom", () => {
    const foot = src.slice(src.indexOf('data-part="menu-foot"') - 60, src.indexOf('data-part="menu-foot"') + 120);
    expect(foot).toContain("mt-auto");
    expect(foot).toContain("shrink-0");
    expect(src.indexOf('data-part="menu-foot"')).toBeGreaterThan(src.indexOf("</nav>"));
    expect(src.indexOf('data-part="menu-foot-rows"')).toBeGreaterThan(src.indexOf('data-part="menu-foot"'));
  });
  it("on a short window (900 px or less) the rows are a little tighter (36 px) so more fit; the list still scrolls", () => {
    expect(src).toContain("[@media(max-height:900px)]:[--dk-side-row:36px]");
    expect(src).toContain("[@media(max-height:900px)]:[&_[data-nav-row]]:min-h-9");
  });
});
