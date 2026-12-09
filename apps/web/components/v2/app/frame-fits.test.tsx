import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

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

// 9 Dec 2026: "Conversations" broke in the middle of the word in the phone's bar (five cells of about 70 px). A cell's word has to be short enough to stand on one line.
describe("the words of the phone's bottom bar are short enough for one line", () => {
  const IDS = ["v6-today", "v6-calls", "v6-chats", "v6-leads", "v6-jobs"];
  it.each(["en", "te", "hi", "kn"] as const)("%s: no word of the bar is longer than 9 letters (English) or 11 (the other scripts)", (lang) => {
    const dict = appDict(lang) as Record<string, string>;
    const longest = lang === "en" ? 9 : 11;
    for (const id of IDS) {
      const word = dict[`nav.tab.${id}`] ?? dict[`nav.item.${id}`];
      expect(word, `${lang} ${id}`).toBeTruthy();
      expect([...word].length, `${lang} ${id}: ${word}`).toBeLessThanOrEqual(longest);
    }
  });
});

