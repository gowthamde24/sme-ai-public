import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(join(import.meta.dirname, "live.css"), "utf8");

describe("short-answer text boxes (owner, 5 Dec 2026)", () => {
  it("a textarea of 2 to 4 rows starts at two rows, grows to about five, then scrolls; long boxes are not touched", () => {
    expect(css).toMatch(/textarea:is\(\[rows="2"\], \[rows="3"\], \[rows="4"\]\)\s*\{[^}]*field-sizing: content/);
    expect(css).toMatch(/min-height: calc\(2lh/);
    expect(css).toMatch(/max-height: calc\(5lh/);
    expect(css).not.toMatch(/\[rows="5"\]|\[rows="8"\]|\[rows="10"\]/);
  });
  it("an empty box stays at two rows whatever its placeholder says", () => {
    expect(css).toMatch(/:placeholder-shown\s*\{[^}]*field-sizing: fixed[^}]*height: calc\(2lh/);
  });
  it("no textarea shows a resize grip", () => {
    expect(css).toMatch(/\[data-ui="v2"\] textarea \{ resize: none; \}/);
  });
  it("the test-call box asks for two rows", () => {
    const src = readFileSync(join(import.meta.dirname, "../components/v2/app/calls/TestCallForm.tsx"), "utf8");
    expect(src).toMatch(/id="tc-goal"[^>]*rows=\{2\}|rows=\{2\}[^>]*id="tc-goal"/s);
  });
});
