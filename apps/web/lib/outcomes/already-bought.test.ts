import { describe, expect, it } from "vitest";

import { CATEGORIES, CATEGORIES_OF } from "./types";

describe("outcome categories (C1's outcomes.md: already_bought is a negative outcome)", () => {
  it("knows already_bought, so one such outcome does not break the customer's outcomes panel", () => {
    expect(CATEGORIES).toContain("already_bought");
    expect(CATEGORIES_OF.negative).toContain("already_bought");
    for (const group of Object.values(CATEGORIES_OF)) for (const c of group) expect(CATEGORIES).toContain(c);
  });
});
