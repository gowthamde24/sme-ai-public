import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/** 29 Dec 2026: an English page downloaded three Indic web fonts because the language pickers' options are written in those scripts. The options use the system's own font. */
describe("the options of a picker", () => {
  it("use the system font, so a closed picker never fetches an Indic web font", () => {
    const css = readFileSync(join(__dirname, "reset.css"), "utf8");
    expect(css).toMatch(/\[data-ui="v2"\] option \{\s*font-family: system-ui, sans-serif;\s*\}/);
  });
});
