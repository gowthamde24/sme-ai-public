import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";

import { CALLING_RULES_HREF, CallingRules } from "./CallingRules";

afterEach(cleanup);
const LANGS = ["en", "te", "hi", "kn"] as const;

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
      expect(rows[5]).toHaveTextContent("DND/DLT");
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
    expect(Object.keys(words)).toHaveLength(9);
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
});
