import { describe, expect, it } from "vitest";

import { parseItemSummary } from "@/lib/api/catalogue";
import { summaryJson } from "@/lib/api/catalogue-fixtures";
import { productOf } from "@/lib/api/what-you-sell";

import { buildProduct, priceProblem, productSaveInput } from "./forms";
import { oldPagesOf } from "./style";

const ID = "c27a36f2-ef14-5f33-b10f-3e03bade04aa";
const form = { name: "Silk cushion cover", price: "12,50,000", colours: [], stock: "in_stock" as const, count: "", band: "" as const };

describe("What you sell for a business type with photo items", () => {
  it("needs no colour, takes a price above ₹10 lakh and reads no fabric from the name", () => {
    const built = buildProduct(ID, form, null, true, true);
    expect(built.ok && built.entry.keep).toMatchObject({ fabric: "other", product: { description: null } });
    expect(built.ok && productSaveInput(built.entry, true, form.price)).toMatchObject({ product: { description: null }, colours: [], price: { rupees: 1_250_000 } });
    expect(priceProblem("products", form, true)).toBeNull();
  });
  it("keeps the description of the item it changes", () => {
    const prior = productOf(parseItemSummary(summaryJson({ item_kind: "product", description: "Queen size", fabric: null, fabric_label: null, colours: [] })));
    const built = buildProduct(ID, form, prior, true, true);
    expect(built.ok && built.entry.keep.product).toEqual({ description: "Queen size" });
  });
  it("a saree shop's sheet is as strict as before and sends no product", () => {
    expect(buildProduct(ID, { ...form, price: "8500" }, null, true)).toMatchObject({ ok: false, code: "colours" });
    expect(buildProduct(ID, { ...form, colours: ["red"] }, null, true)).toMatchObject({ ok: false, code: "price" });
    const built = buildProduct(ID, { ...form, name: "Kanchi pattu", price: "8500", colours: ["red"] }, null, true);
    expect(built.ok && built.entry.keep).toEqual({ zari: "none", border: null, occasions: [], active: false, fabric: "kanchi_pattu" });
    expect(built.ok && "product" in productSaveInput(built.entry, true, "8500")).toBe(false);
  });
  it("properties and a wholesaler's price list get the way to their photo items; without the module nothing changes", () => {
    expect(oldPagesOf("properties", ["catalogue", "photo_items"], false).map((o) => o.path)).toContain("/catalogue");
    expect(oldPagesOf("pricelist", ["quotes"], false)).toEqual([{ path: "/price-list", word: "old" }]);
  });
});
