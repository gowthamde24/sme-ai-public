import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/** 29 Dec 2026: an English page downloaded three Indic web fonts (about 200 KB) because a closed language picker measures its options, written in those scripts, in its own font. The language selects use the Latin font and the system's own fonts. */
describe("the language selects", () => {
  it("use a font stack without the Indic web fonts", () => {
    const css = readFileSync(join(__dirname, "reset.css"), "utf8");
    expect(css).toMatch(/\[data-ui="v2"\] select\[data-lang-names\] \{\s*font-family: var\(--v2-font-sans, system-ui\), system-ui, sans-serif;\s*\}/);
  });
  it("the top bar's LangSelect and the composer's language drop carry the mark", () => {
    const root = join(__dirname, "..");
    expect(readFileSync(join(root, "components/v2/controls/LangSelect.tsx"), "utf8")).toContain('data-lang-names=""');
    expect(readFileSync(join(root, "components/v2/app/today/v6/CommandBar6.tsx"), "utf8")).toContain('<select data-lang-names=""');
  });
});
