import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";

import { CALLING_RULES_HREF, CallingRules } from "./CallingRules";

afterEach(cleanup);
const LANGS = ["en", "te", "hi", "kn"] as const;

describe("the business's own calling hours under rule 2 (app audit 22 Dec, item 22)", () => {
  it("are said under the law's 10:00 to 21:00 only when narrower, the rule's own words unchanged", async () => {
    const { ownCallHours } = await import("@/lib/limits/night");
    const words = wordsFor("en", ["calling.rules."]);
    const t = (k: string, v?: Record<string, string>) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => v?.[n] ?? "");
    const limits = (from: number, to: number) => ({ messageHours: null, callHours: null, kinds: [], caps: [], effective: { messages: null, calls: { days: [1], from, to, narrowedBy: "call_settings" } } }) as never;
    const own = ownCallHours(limits(600, 1140), t);
    expect(own).toBe("Your calls go out 10 am to 7 pm (your setting).");
    expect(ownCallHours(limits(600, 1260), t)).toBeNull(); // the law's own window: nothing to add
    expect(ownCallHours(null, t)).toBeNull();
    const { container } = render(<CallingRules words={words} own={own} />);
    const rows = within(container.querySelector("ol") as HTMLElement).getAllByRole("listitem");
    expect(rows[1]).toHaveTextContent("Calls are made only between 10:00 and 21:00.");
    expect(rows[1]).toHaveTextContent("Your calls go out 10 am to 7 pm (your setting).");
  });
});

describe("CallingRules: one block, one set of words, four languages", () => {
  for (const lang of LANGS) {
    it(`${lang}: title, six numbered rows in the language's own words, and Learn more to the acceptable-use page`, () => {
      const words = wordsFor(lang, ["calling.rules."]);
      const dict = appDict(lang) as Record<string, string>;
      const { container } = render(<CallingRules words={words} />);
      expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(dict["calling.rules.title"]);
      const rows = within(container.querySelector("ol") as HTMLElement).getAllByRole("listitem");
      expect(rows).toHaveLength(6);
      rows.forEach((row, i) => expect(row).toHaveTextContent(dict[`calling.rules.${i + 1}`]));
      expect(rows[1]).toHaveTextContent("10:00");
      expect(rows[1]).toHaveTextContent("21:00");
      expect(rows[5]).toHaveTextContent(lang === "kn" ? "ಡಿಎನ್‌ಡಿ/ಡಿಎಲ್‌ಟಿ" : "DND/DLT"); // Kannada in Kannada letters (owner, 14 Dec 2026)
      const more = screen.getByRole("link", { name: dict["calling.rules.more"] });
      expect(more).toHaveAttribute("href", CALLING_RULES_HREF);
      expect(CALLING_RULES_HREF).toBe("/acceptable-use");
      // no raw key anywhere
      expect(container.textContent).not.toMatch(/calling\.rules\./);
    });
  }

  it("the pages ask the store for ONLY the calling.rules. prefix, and the block has no word of its own", () => {
    const words = wordsFor("en", ["calling.rules."]);
    expect(Object.keys(words).every((k) => k.startsWith("calling.rules."))).toBe(true);
    expect(Object.keys(words)).toHaveLength(11); // (calling.rules.own: the business's own hours under rule 2)
  });

  it("folded, the summary says 'Read the six rules' (and the rules are still in the page); open, the summary is just the heading", () => {
    const words = wordsFor("en", ["calling.rules."]);
    const { container, rerender } = render(<CallingRules words={words} open={false} />);
    expect((container.querySelector("details") as HTMLDetailsElement).open).toBe(false);
    expect(screen.getByText("Read the six rules")).toBeInTheDocument();
    expect(container.querySelectorAll("li")).toHaveLength(6);
    rerender(<CallingRules words={words} open />);
    expect((container.querySelector("details") as HTMLDetailsElement).open).toBe(true);
  });

  it("opened by pressing the summary, it can be closed by pressing it again, and the summary says what pressing does (Read ... when folded, Hide ... when open)", () => {
    const words = wordsFor("en", ["calling.rules."]);
    const { container } = render(<CallingRules words={words} open={false} />);
    const details = container.querySelector("details") as HTMLDetailsElement;
    const summary = container.querySelector("summary") as HTMLElement;
    // both labels are in the summary; the folded/open look decides which shows (group-open:)
    const read = summary.querySelector("[data-part=rules-read]") as HTMLElement;
    const hide = summary.querySelector("[data-part=rules-hide]") as HTMLElement;
    expect(read).toHaveTextContent("Read the six rules");
    expect(hide).toHaveTextContent("Hide the six rules");
    expect(read.className).toContain("group-open:hidden");
    expect(hide.className).toContain("hidden");
    expect(hide.className).toContain("group-open:inline");
    fireEvent.click(summary);
    expect(details.open).toBe(true);
    fireEvent.click(summary);
    expect(details.open).toBe(false);
    // the summary is the native disclosure button: reachable by keyboard, announced as expanded or collapsed
    expect(summary.tagName).toBe("SUMMARY");
    expect(summary.getAttribute("tabindex")).not.toBe("-1");
  });

  for (const lang of ["te", "hi", "kn"] as const) {
    it(`${lang}: the 'hide' words exist in the language's own script`, () => {
      const hideWord = (appDict(lang) as Record<string, string>)["calling.rules.hide"];
      expect(hideWord).not.toBe((appDict("en") as Record<string, string>)["calling.rules.hide"]);
      expect(hideWord).toMatch(lang === "te" ? /[ఀ-౿]/ : lang === "hi" ? /[ऀ-ॿ]/ : /[ಀ-೿]/);
    });
  }
});
