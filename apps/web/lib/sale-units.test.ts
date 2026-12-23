import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { SALE_UNITS, countText, unitText } from "./sale-units";

describe("the selling units", () => {
  it("are the API's own list, so a price list or a quote with any of them can be read", () => {
    const py = readFileSync(join(__dirname, "../../../services/ai-api/app/units.py"), "utf8");
    const line = /^SALE_UNITS: tuple\[str, \.\.\.\] = \((.*)\)$/m.exec(py);
    expect([...(line?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((m) => m[1])).toEqual([...SALE_UNITS]);
  });
  it("read as words, never as a code", () => {
    expect(unitText("sq_ft")).toBe("sq ft");
    expect(["piece", "box", "bag", "sq_ft", "cft"].map((u) => countText(3, u))).toEqual(["3 pieces", "3 boxes", "3 bags", "3 sq ft", "3 cft"]);
    expect(countText(1, "bag")).toBe("1 bag");
  });
});
