import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./LazyItemFieldsProduct", async () => ({ ItemFieldsProduct: (await import("./ItemFieldsProduct")).ItemFieldsProduct }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));

import { catalogueWords } from "@/app/app/tenants/[tenantId]/catalogue/catalogue-words";
import { parseItem, parseItemSummary } from "@/lib/api/catalogue";
import { itemJson, summaryJson } from "@/lib/api/catalogue-fixtures";

import { CatalogueView } from "./CatalogueView";
import { ItemEditor, type ItemEditorProps } from "./ItemEditor";
import { ItemView } from "./ItemView";
import { BASE, file, makeWorld } from "./catalogue-test-kit";
import { EMPTY_QUERY, itemRupeesToPaise, narrow } from "./catalogue-logic";

const ID = "c27a36f2-ef14-5f33-b10f-3e03bade04aa";
const DISHES = { modules: ["catalogue", "photo_items"], labels: { en: { "word.item": "Dish", "word.items": "Dishes" } } };
const WORDS = catalogueWords("en", true, DISHES);
const PLAIN = { item_kind: "product", name: "Paneer butter masala", description: "Serves two, mild", fabric: null, fabric_label: null, zari: "none", border: null, occasions: [], colours: [] };

let n = 0;
beforeEach(() => {
  n = 0;
  vi.spyOn(crypto, "randomUUID").mockImplementation(() => `0f8a927d-7777-4a77-8a77-${String(++n).padStart(12, "0")}` as `${string}-${string}-${string}-${string}-${string}`);
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function show(over: Partial<ItemEditorProps> = {}) {
  const world = makeWorld(null);
  const go = vi.fn();
  render(<ItemEditor product simple base={BASE} itemId={ID} item={null} role="owner" words={WORDS} uploadUrl="/u" actions={world.actions} uploader={world.uploader} prepare={vi.fn(async (f: File) => ({ ok: true as const, blob: f as Blob }))} go={go} {...over} />);
  return { world, go };
}
const save = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save" })));

describe("adding an item of any business", () => {
  it("the photo comes first, then name, price and description; no field of a saree is there", () => {
    show();
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/saree|fabric|zari|border|occasion/i);
    expect(text.indexOf("Take a photo")).toBeLessThan(text.indexOf("The name your customers use"));
    expect(text.indexOf("The name your customers use")).toBeLessThan(text.indexOf("Exact price"));
    expect(text.indexOf("Exact price")).toBeLessThan(text.indexOf("Description"));
    expect(document.querySelector("details")).not.toHaveAttribute("open");
  });

  it("a name alone is enough: without a photo it is saved and not shown", async () => {
    const { world, go } = show();
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Curd rice" } });
    await save();
    expect(world.actions.save).toHaveBeenCalledTimes(1);
    expect(world.actions.save.mock.calls[0][1]).toMatchObject({ name: "Curd rice", product: { description: null }, colours: [], priceBand: null, active: false });
    expect(go).toHaveBeenCalled();
  });

  it("with a photo, a price and a description it is saved, the photo goes up and it is shown", async () => {
    const { world } = show();
    fireEvent.change(document.querySelector("input[data-input=take]") as HTMLInputElement, { target: { files: [file()] } });
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Teak bed" } });
    fireEvent.change(screen.getByLabelText("Exact price (₹)"), { target: { value: "68,50,000" } });
    fireEvent.change(screen.getByLabelText("Description"), { target: { value: " Queen size " } });
    await save();
    const calls = world.actions.save.mock.calls;
    expect(calls[0][1]).toMatchObject({ product: { description: "Queen size" }, price: { rupees: 6_850_000 }, priceBand: "above_50k", active: false });
    expect(calls[1][1]).toMatchObject({ active: true });
    expect(world.uploader).toHaveBeenCalledTimes(1);
  });

  it("a price that is not one is refused in the item's own limits", async () => {
    const { world } = show();
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Teak bed" } });
    fireEvent.change(screen.getByLabelText("Exact price (₹)"), { target: { value: "on request" } });
    await save();
    expect(world.actions.save).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("₹100 crore");
    expect(itemRupeesToPaise("68.5 lakh")).toBe(685_000_000);
  });
});

describe("looking at items", () => {
  it("the item's page shows the description and nothing of a saree", () => {
    render(<ItemView base={BASE} item={parseItem(itemJson(PLAIN))} role="owner" words={WORDS} lead={null} saved={false} send={null} />);
    expect(document.querySelector("[data-part=details]")).toHaveTextContent("Serves two, mild");
    expect(document.body.textContent).not.toMatch(/saree|fabric|zari|border|occasion/i);
  });

  it("the list shows them, searches the description and offers no fabric or occasion", () => {
    const row = parseItemSummary(summaryJson(PLAIN));
    render(<CatalogueView ds simple product base={BASE} words={WORDS} role="owner" query={EMPTY_QUERY} items={[row]} more={null} lead={null} />);
    expect(document.body.textContent).toMatch(/Serves two, mild/);
    expect(document.body.textContent).toMatch(/1 dish/);
    expect(document.body.textContent).not.toMatch(/saree|fabric|occasion|\{/i);
    expect(narrow([row], { ...EMPTY_QUERY, q: "mild" })).toHaveLength(1);
  });

  it("the parser takes a product without a fabric, and still refuses a saree without one", () => {
    expect(parseItem(itemJson({ ...PLAIN, price_paise: 685_000_000 })).fabric).toBeNull();
    expect(() => parseItem(itemJson({ fabric: null, fabric_label: null }))).toThrow();
  });
});
