import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { frameBand } from "./frame-style";

// Owner bug, 5 Dec: the Performance page scrolled with nothing in it (a white band under the frame) and the side menu was pushed up.
// Cause: the cookie notice sat in the page flow after the app frame (+55 px of document), and the menu used scrollIntoView, which also scrolls the page and the box around the list.
describe("the app frame fits the window", () => {
  it("the cookie notice's wrapper in the root layout is fixed to the window edge, so it never makes the document taller than the frame", () => {
    const src = readFileSync(join(process.cwd(), "app/layout.tsx"), "utf8");
    // in the APP it is fixed; only the public website (no app frame there) keeps it sticky, so it never lies over the footer's links (7 Dec 2026)
    expect(src).toContain('className={websiteOnly() ? "sticky bottom-0 z-[70]" : "fixed inset-x-0 bottom-0 z-[70]"}');
    expect(src.match(/sticky bottom-0/g)).toHaveLength(1);
  });
  it("the side menu box is as tall as the window and clips, so nothing can scroll it out of place", () => {
    expect(frameBand).toMatch(/\bh-dvh\b/);
    expect(frameBand).toMatch(/\bsticky\b/);
    expect(frameBand).toMatch(/\boverflow-y-clip\b/);
  });
  it("the side menu moves only its own list to show the current row (no scrollIntoView)", () => {
    const src = readFileSync(join(process.cwd(), "components/v2/app/SideNav.tsx"), "utf8");
    expect(src).not.toMatch(/scrollIntoView/);
  });
});
