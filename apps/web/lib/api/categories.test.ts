import { describe, expect, it } from "vitest";

import { ApiRequestError } from "./client";
import { assignCategory, categoryRefusal, parseCategories } from "./categories";

const U = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

describe("categories client", () => {
  it("reads the list with its counts and the items without a category, and drops a row that is not a category", () => {
    const c = parseCategories({ items: [{ id: U(1), name: "Uppada", order: 0, products: 3, entries: 1, list_items: 2 }, { id: "nope", name: "x" }], without_category: { products: 5, entries: 2 }, limit: 60 });
    expect(c.items).toEqual([{ id: U(1), name: "Uppada", order: 0, products: 3, entries: 1, listItems: 2 }]);
    expect(c.without).toEqual({ products: 5, entries: 2 });
  });
  it("refuses a body the API would refuse before asking: no items, over 200, a bad id", async () => {
    await expect(assignCategory("t", U(1), null, [])).rejects.toThrow();
    await expect(assignCategory("t", U(1), null, Array.from({ length: 201 }, (_, i) => ({ kind: "product" as const, id: U(i + 10) })))).rejects.toThrow();
    await expect(assignCategory("t", U(1), null, [{ kind: "product", id: "x" }])).rejects.toThrow();
  });
  it("turns a refusal into a closed word", () => {
    const e = (status: number, code: string) => new ApiRequestError(status, code, "x");
    expect(categoryRefusal(e(409, "name_taken"))).toBe("name_taken");
    expect(categoryRefusal(e(409, "category_limit"))).toBe("category_limit");
    expect(categoryRefusal(e(422, "items_not_set"))).toBe("items_not_set");
    expect(categoryRefusal(e(422, "validation_error"))).toBe("invalid");
    expect(categoryRefusal(e(403, "forbidden"))).toBe("forbidden");
    expect(categoryRefusal(e(403, "mfa_required"))).toBe("mfa");
    expect(categoryRefusal(new Error("x"))).toBe("down");
  });
});
