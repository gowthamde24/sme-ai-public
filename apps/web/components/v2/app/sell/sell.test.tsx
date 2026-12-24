import { readFileSync } from "node:fs";
import path from "node:path";
import { expectNoSentenceForm } from "@/test/helpers/no-sentence-form";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseSellList, parseSellReading } from "@/lib/api/what-you-sell";
import { wireSell } from "@/lib/sell/fixtures";
import { EMPTY, buildEntry } from "@/lib/sell/forms";
import { isEntryId } from "@/lib/sell/ids";
import { readSaid, severalIn } from "@/lib/sell/say";
import { manyIn } from "@/lib/sell/say-many";
import { sellExamples } from "@/lib/sell/text";
import { SELL_STYLES, type SellEntry, type SellForm, type SellStyle } from "@/lib/sell/types";

import { SellSection } from "./SellSection";
import type { SellActions } from "./types";

// the sheet is its own lazy chunk on a real page; a unit test draws it at once
vi.mock("./LazyWork", async () => {
  const { default: Work } = await import("./SellWork");
  return { loadWork: async () => undefined, LazyWork: (p: Parameters<typeof Work>[0]) => <Work {...p} /> };
});

afterEach(cleanup);
const dict = appDict("en") as Record<string, string>;
const wordsOf = (d: Record<string, string>) => Object.fromEntries(Object.entries(d).filter(([k]) => k.startsWith("jobs.sell.") || k.startsWith("wls.") || /^catalogue\.(colour|fabric|band)\./.test(k) || ["catalogue.field.fabric", "catalogue.field.price_band", "catalogue.err.band"].includes(k) || k === "jobs.tb.s5.security"));
const words = wordsOf(dict);
const BASE = "/app/tenants/t";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const entriesOf = (s: SellStyle) => parseSellList(wireSell(s), s);

function actions(over: Partial<SellActions> = {}): SellActions {
  return {
    // the mock's save: what the page's action does in test mode (checks the form, answers the entry)
    save: vi.fn(async (style: SellStyle, id: string | null, form: SellForm[SellStyle]) => {
      if (id !== null && !isEntryId(id)) return { ok: false as const, kind: "invalid" as const, error: "refused: id" }; // (the action's own check, before anything else)
      const built = buildEntry(style, id ?? "5e110009-0000-4000-8000-000000000001", form, null, true);
      return built.ok ? { ok: true as const, data: { entry: built.entry, photosPath: null, note: null } } : { ok: false as const, kind: "invalid" as const, error: `refused: ${built.code}` };
    }),
    remove: vi.fn(async (_style: SellStyle, id: string) => ({ ok: true as const, data: { id } })),
    understand: vi.fn(async (style: SellStyle, text: string) => ({ ok: true as const, data: { ...readSaid(style, text), several: severalIn(style, text), many: style === "products" ? manyIn(text) : null } })),
    read: vi.fn(async () => ({ ok: true as const, data: { entries: [], unclear: true, notes: [] } })),
    readProducts: vi.fn(async () => ({ ok: true as const, data: { drafts: [], unclear: true, notes: [], readBy: null, pages: 0 } })),
    readSheet: vi.fn(async (style: SellStyle) => ({ ok: true as const, data: { entries: entriesOf(style).slice(0, 2) } })),
    ...over,
  };
}
const section = (style: SellStyle, o: { actions?: SellActions | null; live?: boolean; ownerPrice?: boolean; entries?: SellEntry[]; paths?: { photos: string | null; sheet: string | null }; w?: Record<string, string> } = {}) =>
  render(<SellSection style={style} entries={o.entries ?? entriesOf(style)} words={o.w ?? words} base={BASE} actions={o.actions === undefined ? actions() : o.actions} live={o.live ?? false} ownerPrice={o.ownerPrice ?? true} paths={o.paths ?? { photos: null, sheet: null }} oldLinks={[]} />);

describe("each of the five styles draws its list in its own words", () => {
  it.each([
    ["products", "Products", "Add a product", "Kanjivaram silk saree", "₹8,500"],
    ["services", "Services", "Add a service", "Haircut", "₹200"],
    ["courses", "Courses", "Add a course", "NEET crash course", "₹24,000"],
    ["properties", "Properties", "Add a property", "2 BHK flat, Kukatpally", "₹68 lakh"],
    ["pricelist", "Price lists", "Add an item", "Cotton shirting 40s", "50 m+ ₹118"],
  ] as const)("%s", (style, title, add, first, price) => {
    section(style);
    expect(screen.getByRole("heading", { name: new RegExp(title) })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: add })).toBeInTheDocument();
    const rows = document.querySelectorAll("[data-entry]");
    expect(rows).toHaveLength(entriesOf(style).length);
    expect(rows[0].textContent).toContain(first);
    expect(rows[0].textContent).toContain(price);
    expect(document.querySelector('[data-part="what-you-sell"]')).toHaveAttribute("data-sell-kind", style);
  });
  it("an empty list says what to do, in one sentence", () => {
    section("services", { entries: [] });
    expect(screen.getByText(/Nothing here yet\. Say it, take a photo or import a sheet/)).toBeInTheDocument();
  });
  it("a long list (8 or more) has a search box by name; a short one does not; nothing found says so (26 Nov 2026: a saree shop's 40 products had none)", () => {
    const base = entriesOf("products");
    const many = Array.from({ length: 9 }, (_, i) => ({ ...base[i % base.length], id: `5e110009-0000-4000-8000-0000000000${String(10 + i)}`, name: i === 4 ? "Kanchi pattu bridal" : `Saree ${i}` }) as SellEntry);
    section("products", { entries: many.slice(0, 3) });
    expect(document.querySelector('[data-part="find"]')).toBeNull();
    cleanup();
    section("products", { entries: many });
    const find = document.querySelector('[data-part="find"]') as HTMLInputElement;
    expect(find).toHaveAttribute("aria-label", "Search by name");
    fireEvent.change(find, { target: { value: "kanchi" } });
    expect(document.querySelectorAll("[data-entry]")).toHaveLength(1);
    fireEvent.change(find, { target: { value: "zzz" } });
    expect(screen.getByText("Nothing matches that. Try fewer letters.")).toBeInTheDocument();
    expect(document.querySelectorAll("[data-entry]")).toHaveLength(0);
  });
  it("the three ways to fill it, each with its own words and the style's example sentence", () => {
    section("properties");
    const fill = document.querySelector('[data-part="fill"]') as HTMLElement;
    expect(within(fill).getByText("Say it")).toBeInTheDocument();
    expect(within(fill).getByText("Photograph a price list")).toBeInTheDocument();
    expect(within(fill).getByText("Import a sheet")).toBeInTheDocument();
    expect(within(fill).getByText(/2 BHK flat in Kukatpally, 1,150 sq ft, 68 lakh, available/)).toBeInTheDocument();
  });
});

describe("the photo button says what it does (owner, 22 Dec 2026)", () => {
  it("products: \"Take photos\" (it opens the catalogue's photo page); the four list styles: \"Photograph a price list\" (it reads a photographed list)", () => {
    section("products");
    expect(within(document.querySelector('[data-part="fill"]') as HTMLElement).getByText("Take photos")).toBeInTheDocument();
    cleanup();
    for (const style of ["pricelist", "services", "courses", "properties"] as const) {
      section(style);
      const fill = document.querySelector('[data-part="fill"]') as HTMLElement;
      expect(within(fill).getByText("Photograph a price list")).toBeInTheDocument();
      expect(within(fill).queryByText("Take photos")).toBeNull();
      cleanup();
    }
  });
  it("the list reader's sheet has the same title as its button", async () => {
    section("pricelist", { live: true, paths: { photos: null, sheet: "/price-list" } });
    fireEvent.click(screen.getByText("Photograph a price list"));
    expect(await screen.findByRole("dialog", { name: "Photograph a price list" })).toBeInTheDocument();
  });
});

describe("who may change it", () => {
  it("Sales and Viewer read: no buttons, no tappable rows", () => {
    section("products", { actions: null });
    expect(document.querySelector('[data-part="fill"]')).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Kanjivaram silk saree")).toBeInTheDocument();
  });
  it("in a real workspace Take photos and Import a sheet go to the pages that exist (the catalogue's photo page, the price list's import); with no page they open the sheet", () => {
    section("products", { live: true, paths: { photos: "/catalogue/new", sheet: null } });
    expect(document.querySelector('[data-way="photos"]')).toHaveAttribute("href", `${BASE}/catalogue/new`);
    expect(document.querySelector('[data-way="sheet"]')?.tagName).toBe("BUTTON");
    cleanup();
    section("pricelist", { live: true, paths: { photos: null, sheet: "/price-list" } });
    expect(document.querySelector('[data-way="sheet"]')).toHaveAttribute("href", `${BASE}/price-list`);
  });
});

describe("add and change", () => {
  it("add a product: the name, the price, the colours and the stock, in two sentences; Save sends them and the new row is on top", async () => {
    const a = actions();
    section("products", { actions: a });
    fireEvent.click(screen.getByRole("button", { name: "Add a product" }));
    const dialog = await screen.findByRole("dialog", { name: "Add a product" });
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "Red Kanchi silk" } });
    fireEvent.change(within(dialog).getByLabelText("Price in rupees"), { target: { value: "9,000" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Red" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Gold" }));
    fireEvent.change(within(dialog).getByLabelText("Stock"), { target: { value: "few_left" } });
    fireEvent.change(within(dialog).getByLabelText("How many"), { target: { value: "2" } });
    expect(within(dialog).getByText("2 colours")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Save product" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    expect(a.save).toHaveBeenCalledWith("products", null, { name: "Red Kanchi silk", price: "9,000", colours: ["red", "gold"], stock: "few_left", count: "2", band: "", fabric: "" }, { freshId: expect.stringMatching(UUID) });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect((document.querySelector("[data-entry]") as HTMLElement).textContent).toContain("Red Kanchi silk");
    expect(document.querySelectorAll("[data-entry]")).toHaveLength(5);
  });
  it("no more than four choices in the main sentences; the rest is under More choices", async () => {
    section("services");
    fireEvent.click(screen.getByRole("button", { name: "Add a service" }));
    const dialog = await screen.findByRole("dialog");
    const form = dialog.querySelector('[data-part="form"]') as HTMLElement;
    const more = form.querySelector('[data-part="more-choices"]') as HTMLElement;
    const main = [...form.querySelectorAll("input, select, textarea")].filter((el) => !more.contains(el));
    expect(main.length - 1).toBeLessThanOrEqual(4); // (the name is the field, the rest are the choices inside the sentence)
    expect(within(more).getByText("More choices")).toBeInTheDocument();
  });
  it("a row of an uploaded price list (its id is a product code) opens read-only, with the way to the Price list page: no fields, no Save, no Remove", async () => {
    const [first] = entriesOf("pricelist") as Extract<SellEntry, { style: "pricelist" }>[];
    const a = actions();
    section("pricelist", { actions: a, live: true, entries: [{ ...first, id: "CEM-50", name: "Cement", unit: "bag", moq: 10, rates: [{ fromQty: 10, ratePaise: 38_000 }] }] });
    fireEvent.click(screen.getByText("Cement"));
    const dialog = await screen.findByRole("dialog", { name: "Price lists" });
    expect(dialog.textContent).toContain("10 bags+ ₹380");
    expect(within(dialog).getByRole("link", { name: "Open the price list" })).toHaveAttribute("href", `${BASE}/price-list`);
    expect(dialog.querySelector("form, input, select, [data-action=remove]")).toBeNull();
    // and the server would refuse such an id: this fake save refuses it too
    expect((await a.save("pricelist", "CEM-50", { ...EMPTY.pricelist, name: "Cement" })).ok).toBe(false);
  });
  it("a saved item keeps its unit, and a new one is not saved until the owner chose one: nothing says piece by itself", async () => {
    const [first] = entriesOf("pricelist") as Extract<SellEntry, { style: "pricelist" }>[];
    const a = actions();
    section("pricelist", { actions: a, entries: [{ ...first, name: "Cement", unit: "bag" }] });
    fireEvent.click(screen.getByText("Cement"));
    fireEvent.click(within(await screen.findByRole("dialog", { name: "Change an item" })).getByRole("button", { name: "Save item" }));
    await waitFor(() => expect(a.save).toHaveBeenCalled());
    expect(vi.mocked(a.save).mock.calls[0][2]).toMatchObject({ unit: "bag" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Add an item" }));
    const dialog = await screen.findByRole("dialog", { name: "Add an item" });
    const unit = within(dialog).getByLabelText("Counted in") as HTMLSelectElement;
    expect(unit.selectedOptions[0].textContent).toBe("Choose");
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "Sand" } });
    fireEvent.change(within(dialog).getByLabelText("Smallest order"), { target: { value: "1" } });
    fireEvent.change(within(dialog).getByLabelText("From quantity"), { target: { value: "1" } });
    fireEvent.change(within(dialog).getByLabelText("Rate in rupees"), { target: { value: "2000" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save item" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Choose what it is counted in, like piece, kg or bag.");
    expect(unit).toHaveAttribute("aria-invalid", "true");
    expect(a.save).toHaveBeenCalledTimes(1);
    fireEvent.change(unit, { target: { value: "tonne" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save item" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(2));
    expect(vi.mocked(a.save).mock.calls[1][2]).toMatchObject({ unit: "tonne" });
  });
  it("one of several drafts is changed and saved: the others stay on the card, with their notes", async () => {
    const draft = (name: string) => ({ name, moq: 1, unit: "bag", rates: [{ from_qty: 1, rate_paise: 38_000 }], good_until: null });
    const data = parseSellReading({ style: "pricelist", drafts: [draft("Cement"), draft("Wire"), draft("Mesh")], unclear: false, notes: [{ code: "unit_missing", row: 4 }] }, "pricelist");
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data })) });
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000f1" }) })));
    section("pricelist", { actions: a, live: true });
    fireEvent.click(screen.getByText("Import a sheet"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [new File(["Item,Rate,Unit"], "rates.csv", { type: "text/csv" })] } });
    await waitFor(() => expect(dialog.querySelector('[data-part="understood"]')).not.toBeNull());
    const note = "Row 4: I did not find a unit";
    expect(dialog.textContent).toContain(note);
    fireEvent.click(within(dialog).getAllByRole("button", { name: /^Change/ })[0]);
    fireEvent.submit(dialog.querySelector('[data-part="form"]') as HTMLFormElement);
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    const card = await waitFor(() => { const c = dialog.querySelector('[data-part="understood"]'); expect(c).not.toBeNull(); return c as HTMLElement; });
    expect(card.textContent).not.toContain("Cement");
    expect(card.textContent).toContain("Wire");
    expect(card.textContent).toContain("Mesh");
    expect(card.textContent).toContain(note);
  });
  it("a sheet read into drafts: a word we do not know is named, one choice answers for all rows with the same word and stays there to be corrected, and only rows with a unit are saved", async () => {
    const draft = (name: string, over: object) => ({ name, moq: 1, rates: [{ from_qty: 1, rate_paise: 38_000 }], good_until: null, ...over });
    const data = parseSellReading({ style: "pricelist", drafts: [draft("Cement", { unit: "bag" }), draft("Wire", { unit_said: "roll" }), draft("Mesh", { unit_said: "Roll" }), draft("Sand", {}), draft("Gravel", {})], unclear: false, notes: [{ code: "unit_missing", row: 2, said: true }, { code: "unit_missing", row: 4 }] }, "pricelist");
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data })) });
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000f1" }) })));
    section("pricelist", { actions: a, live: true });
    fireEvent.click(screen.getByText("Import a sheet"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [new File(["Item,Rate,Unit"], "rates.csv", { type: "text/csv" })] } });
    await waitFor(() => expect(dialog.querySelector('[data-part="understood"]')).not.toBeNull());
    expect(dialog.textContent).toContain("I do not know the unit “roll”.");
    expect(dialog.textContent).toContain("Row 4: I did not find a unit (piece, metre, kg), so I left it empty.");
    fireEvent.click(dialog.querySelector('[data-action="save-all"]') as HTMLElement);
    await waitFor(() => expect(within(dialog).getByRole("alert")).toHaveTextContent("Some are not complete yet"));
    expect(vi.mocked(a.save).mock.calls.map((c) => (c[2] as SellForm["pricelist"]).name)).toEqual(["Cement"]);
    fireEvent.change(within(dialog).getByLabelText("Items without a unit: what are they counted in?"), { target: { value: "tonne" } });
    const roll = within(dialog).getByLabelText("Items with “roll”: what are they counted in?") as HTMLSelectElement;
    expect(roll.value).toBe("");
    fireEvent.change(roll, { target: { value: "kg" } });
    expect(roll.value).toBe("kg");
    expect(dialog.querySelectorAll('[data-part="unit-problem"]')).toHaveLength(0);
    fireEvent.change(roll, { target: { value: "metre" } }); // a slip, corrected before Save
    fireEvent.click(dialog.querySelector('[data-action="save-all"]') as HTMLElement);
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(5));
    expect(vi.mocked(a.save).mock.calls.slice(1).map((c) => (c[2] as SellForm["pricelist"]).unit)).toEqual(["metre", "metre", "tonne", "tonne"]);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    vi.unstubAllGlobals();
  });
  it("a row opens its sheet filled in; the change is sent with the row's own id and the list shows it", async () => {
    const a = actions();
    section("pricelist", { actions: a });
    fireEvent.click(screen.getByText("Silk blend dupatta"));
    const dialog = await screen.findByRole("dialog", { name: "Change an item" });
    expect(within(dialog).getByLabelText("Name")).toHaveValue("Silk blend dupatta");
    expect(within(dialog).getAllByLabelText("Rate in rupees")).toHaveLength(2);
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "Silk dupatta" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save item" }));
    await waitFor(() => expect(a.save).toHaveBeenCalled());
    expect(vi.mocked(a.save).mock.calls[0][1]).toBe(entriesOf("pricelist")[1].id);
    await waitFor(() => expect(screen.getByText("Silk dupatta")).toBeInTheDocument());
    expect(document.querySelectorAll("[data-entry]")).toHaveLength(3);
  });
  it("the Add an item drawer is plain labelled fields: Name, Smallest order and Counted in, a table of rates with two column headings, Rates valid until with its hint; no sentence with a blank (owner, 29 Nov)", async () => {
    section("pricelist");
    fireEvent.click(screen.getByRole("button", { name: "Add an item" }));
    const dialog = await screen.findByRole("dialog");
    for (const label of ["Name", "Smallest order", "Counted in", "Rates valid until"]) expect(within(dialog).getByLabelText(label)).toBeInTheDocument();
    expect(within(dialog).getByText("Rates for bigger orders")).toBeInTheDocument();
    expect([...dialog.querySelectorAll('[data-part="rates"] [aria-hidden] span')].slice(0, 2).map((x) => x.textContent)).toEqual(["From quantity", "Rate in rupees"]); // no unit yet: the headings name none
    fireEvent.change(within(dialog).getByLabelText("Counted in"), { target: { value: "bag" } });
    expect(within(dialog).getByText(/^From \(/)).toBeInTheDocument();
    expect(within(dialog).getByText(/^Price per .* \(₹\)$/)).toBeInTheDocument();
    expect(within(dialog).getByText("Optional. Leave empty if the rates have no end date.")).toBeInTheDocument();
    expect(dialog.textContent).not.toMatch(/The smallest order is|These rates are good until|₹ .* a /);
    expectNoSentenceForm(dialog);
  });
  it("every style's drawer is free of sentence forms", async () => {
    for (const [style, button] of [["products", "Add a product"], ["services", "Add a service"], ["courses", "Add a course"], ["properties", "Add a property"]] as const) {
      section(style);
      const open = screen.queryByRole("button", { name: button });
      if (!open) { cleanup(); continue; }
      fireEvent.click(open);
      expectNoSentenceForm(await screen.findByRole("dialog"));
      cleanup();
    }
  });
  it("a price list can take another rate and drop one", async () => {
    section("pricelist");
    fireEvent.click(screen.getByRole("button", { name: "Add an item" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog.querySelectorAll('[data-part="rate"]')).toHaveLength(1);
    fireEvent.click(within(dialog).getByRole("button", { name: "Add a rate" }));
    expect(dialog.querySelectorAll('[data-part="rate"]')).toHaveLength(2);
    fireEvent.click(within(dialog).getAllByRole("button", { name: "Remove this rate" })[0]);
    expect(dialog.querySelectorAll('[data-part="rate"]')).toHaveLength(1);
  });
  it("a form that does not fit says why in a sentence and sends nothing", async () => {
    const a = actions();
    section("services", { actions: a });
    fireEvent.click(screen.getByRole("button", { name: "Add a service" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Save service" }));
    expect(await within(dialog).findByText("Please write a name.")).toBeInTheDocument();
    expect(a.save).not.toHaveBeenCalled();
  });
  it("what the server refuses is shown in its sentence and the sheet stays open", async () => {
    const a = actions({ save: vi.fn(async () => ({ ok: false as const, kind: "mfa" as const, error: "Saving needs your two-step code first.", mfa: true })) });
    section("products", { actions: a });
    fireEvent.click(screen.getByText("Mysore silk saree"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Save product" }));
    expect(await within(dialog).findByText("Saving needs your two-step code first.")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
  it("an Admin is told the exact price is the owner's", async () => {
    section("products", { ownerPrice: false });
    fireEvent.click(screen.getByRole("button", { name: "Add a product" }));
    expect(await screen.findByText(/Only the owner sets the exact price/)).toBeInTheDocument();
  });
  it("Escape closes the sheet and the page behind is not left locked", async () => {
    section("services");
    fireEvent.click(screen.getByRole("button", { name: "Add a service" }));
    const dialog = await screen.findByRole("dialog");
    expect(document.body.style.overflow).toBe("hidden");
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.body.style.overflow).toBe("");
  });
});

describe("Say it, Take photos, Import a sheet: nothing is saved until Save", () => {
  it("Say it shows the I-understood card for a whole sentence, and Save sends exactly that", async () => {
    const a = actions();
    section("products", { actions: a });
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog", { name: "Say it" });
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: "Cotton towel, 250 rupees, blue, 10 in stock" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    const card = await screen.findByRole("dialog", { name: "I understood" });
    expect(within(card).getByText("Cotton towel")).toBeInTheDocument();
    expect(within(card).getByText("₹250")).toBeInTheDocument();
    expect(within(card).getByText("10 in stock")).toBeInTheDocument();
    expect(a.save).not.toHaveBeenCalled();
    // a price that was heard is a question: Save waits for the answer
    expect(within(card).getByText("₹250. Is that the price?")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Save" })).toBeDisabled();
    fireEvent.click(within(card).getByRole("button", { name: "Yes" }));
    expect(within(card).queryByText(/Is that the price/)).toBeNull();
    fireEvent.click(within(card).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledWith("products", null, expect.objectContaining({ name: "Cotton towel", price: "250", colours: ["blue"], count: "10" }), { freshId: expect.stringMatching(UUID) }));
  });
  it("what was not said (no colour) opens the form with what was understood and asks for the rest", async () => {
    section("products");
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: "Cotton towel, 250 rupees" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    expect(await screen.findByText(/I got most of it/)).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveValue("Cotton towel");
    // the heard price is not in the field until the owner says yes
    expect(screen.getByLabelText("Price in rupees")).toHaveValue("");
    expect(document.querySelector('[data-part="form-said"]')).toHaveTextContent("Cotton towel, 250 rupees");
    expect(screen.getByRole("button", { name: "Save product" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
    expect(screen.getByLabelText("Price in rupees")).toHaveValue("250");
    expect(screen.getByRole("button", { name: "Save product" })).toBeEnabled();
  });
  it("on the card: what was left out is named, the question has the focus, and after Yes the heading, never Save", async () => {
    section("products");
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: "Cotton towel 250 rupees, blue, model 25" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    const card = await screen.findByRole("dialog", { name: "I understood" });
    expect(card.querySelector('[data-part="left-out"]')).toHaveTextContent("I left out: model 25");
    await waitFor(() => expect(card.querySelector('[data-part="heard-price"]')).toHaveFocus()); // (set just after the card is drawn)
    fireEvent.click(within(card).getByRole("button", { name: "Yes" }));
    await waitFor(() => expect(within(card).getByRole("heading", { name: "I understood" })).toHaveFocus());
  });
  const saySo = async (style: SellStyle, text: string, over: Partial<SellActions> = {}) => {
    const a = actions(over);
    section(style, { actions: a });
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: text } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    await waitFor(() => expect(document.querySelector('[data-part="say"]')).toBeNull());
    return a;
  };
  it("after the last Yes the focus goes to the first field still open (here the colours), not to Save", async () => {
    await saySo("products", "Cotton towel, 250 rupees");
    fireEvent.click(await screen.findByRole("button", { name: "Yes" }));
    await waitFor(() => expect(document.querySelector('[data-part="colours-open"]')).toHaveFocus());
  });
  it("an amount that cannot be saved is not asked: its field shows it and the reason stands there at once", async () => {
    await saySo("products", "Diamond necklace 1500000 rupees, gold");
    expect(await screen.findByRole("alert")).toHaveTextContent("The highest price I can save here is ₹10,00,000");
    expect(screen.queryByText(/Is that the price/)).toBeNull();
    expect(screen.getByLabelText("Price in rupees")).toHaveValue("1500000");
    expect(screen.getByLabelText("Price in rupees")).toHaveAttribute("aria-invalid", "true");
  });
  it("'Honda Activa 125': after Change one press puts the number back into the name, never by itself", async () => {
    await saySo("products", "Honda Activa 125, red");
    expect(await screen.findByText("₹125. Is that the price?")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /back in the name/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(screen.getByLabelText("Name")).toHaveValue("Honda Activa");
    fireEvent.click(screen.getByRole("button", { name: "Put 125 back in the name" }));
    expect(screen.getByLabelText("Name")).toHaveValue("Honda Activa 125");
    expect(screen.getByLabelText("Price in rupees")).toHaveValue("");
    expect(screen.queryByRole("button", { name: /back in the name/ })).toBeNull();
  });
  it("'Saree 1500' misheard and corrected to 1,600: the name stays 'Saree', the button is only offered", async () => {
    await saySo("products", "Saree 1500");
    expect(await screen.findByLabelText("Name")).toHaveValue("Saree");
    fireEvent.change(screen.getByLabelText("Price in rupees"), { target: { value: "1600" } });
    expect(screen.getByLabelText("Name")).toHaveValue("Saree");
    expect(screen.getByRole("button", { name: "Put 1500 back in the name" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Price in rupees"), { target: { value: "1500" } });
    expect(screen.queryByRole("button", { name: /back in the name/ })).toBeNull();
  });
  it("a price list: a quantity that was edited stays after Yes", async () => {
    await saySo("pricelist", "Cotton shirting, 118 rupees");
    expect(await screen.findByText(/₹118\. Is that the price/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("From quantity"), { target: { value: "75" } });
    expect(screen.getByText("75+: ₹118. Is that the price?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
    expect(screen.getByLabelText("From quantity")).toHaveValue("75");
    expect(document.querySelectorAll('[data-part="rate"] input')[1]).toHaveValue("118");
  });
  it("a property's price is shown and saved to the rupee", async () => {
    const a = await saySo("properties", "2 BHK flat in Kukatpally, 1,150 sq ft, 6845678 rupees");
    expect(await screen.findByText("₹68,45,678. Is that the price?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    const sent = (a.save as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(buildEntry("properties", "x", sent[2], null, true)).toMatchObject({ ok: true, entry: { pricePaise: 684_567_800 } });
  });
  it("an Admin is asked about the heard price too: it would be kept as a range the card cannot show", async () => {
    section("products", { ownerPrice: false });
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: "Cotton towel, 250 rupees, blue" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    expect(await screen.findByText("₹250. Is that the price?")).toBeInTheDocument();
    expect(screen.getByLabelText("Price in rupees")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save product" })).toBeDisabled();
  });
  it("Change on the card: the form opens with the owner's words and an empty price, and what they type counts", async () => {
    const a = actions();
    section("products", { actions: a });
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: "Cotton towel, 250 rupees, blue" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    await screen.findByRole("dialog", { name: "I understood" });
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(screen.getByLabelText("Price in rupees")).toHaveValue("");
    expect(document.querySelector('[data-part="form-said"]')).toHaveTextContent("Cotton towel, 250 rupees, blue");
    fireEvent.change(screen.getByLabelText("Price in rupees"), { target: { value: "275" } });
    fireEvent.click(screen.getByRole("button", { name: "Save product" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledWith("products", null, expect.objectContaining({ name: "Cotton towel", price: "275" }), expect.anything()));
  });
  it("no sure price: the form opens with an empty price, the card never says 'I understood'", async () => {
    section("products");
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: "Red towel under 500 rupees" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    expect(await screen.findByLabelText("Price in rupees")).toHaveValue("");
    // no price: a range can be chosen, and none is chosen for the owner; it goes away again when a price is written
    expect(screen.getByLabelText("Price range")).toHaveValue("");
    expect(screen.getByLabelText("Fabric")).toHaveValue("other");
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Mysore silk" } });
    expect(screen.getByLabelText("Fabric")).toHaveValue("mysore_silk"); // the guess is shown, and can be changed
    fireEvent.change(screen.getByLabelText("Price in rupees"), { target: { value: "500" } });
    expect(screen.queryByLabelText("Price range")).toBeNull();
  });
  it("no name in what was said: it says so and keeps the box", async () => {
    section("products");
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: ", 250 rupees" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    expect(await within(dialog).findByText(/I could not find a name in that/)).toBeInTheDocument();
  });
  it("Take photos in test mode lists what it read; Save all saves each one", async () => {
    const a = actions();
    section("courses", { actions: a });
    fireEvent.click(screen.getByText("Photograph a price list"));
    const card = await screen.findByRole("dialog", { name: "I understood" });
    expect(within(card).getByText("NEET crash course")).toBeInTheDocument();
    expect(a.readSheet).toHaveBeenCalledWith("courses", "photos");
    fireEvent.click(within(card).getByRole("button", { name: "Save all" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
  it("a real shop whose reading call is not there yet (404) is told so in one sentence, after the file went up", async () => {
    const a = actions({ read: vi.fn(async () => ({ ok: false as const, kind: "unavailable" as const, error: "This is not ready for your kind of business yet." })) });
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000aa" }) })));
    section("services", { actions: a, live: true });
    fireEvent.click(screen.getByText("Import a sheet"));
    const input = (await screen.findByRole("dialog")).querySelector('[data-part="pick-file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["a,b"], "prices.csv", { type: "text/csv" })] } });
    expect(await screen.findByText("This is not ready for your kind of business yet.")).toBeInTheDocument();
    expect(a.read).toHaveBeenCalledWith("services", { kind: "sheet", fileId: "5e110009-0000-4000-8000-0000000000aa" });
    expect(a.readSheet).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
  it("a new product that has no photo yet offers its photos (the old page), and the row is on the list", async () => {
    const a = actions({ save: vi.fn(async (_s: SellStyle, _i: string | null, form: SellForm[SellStyle]) => {
      const built = buildEntry("products", "5e110009-0000-4000-8000-000000000001", form, null, true);
      if (!built.ok) throw new Error("form");
      return { ok: true as const, data: { entry: built.entry, photosPath: "/catalogue/5e110009-0000-4000-8000-000000000001/edit", note: null } };
    }) });
    section("products", { actions: a, live: true });
    fireEvent.click(screen.getByRole("button", { name: "Add a product" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "Red silk" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Red" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save product" }));
    expect(a.save).toHaveBeenCalledWith("products", null, expect.objectContaining({ price: "", band: "" }), expect.anything()); // no price and no range: not known, nothing invented
    expect(await screen.findByRole("link", { name: "Add photos" })).toHaveAttribute("href", `${BASE}/catalogue/5e110009-0000-4000-8000-000000000001/edit`);
    expect(screen.getByText("Customers do not see it in the catalogue yet: it has no photo.")).toBeInTheDocument();
    expect(document.querySelectorAll("[data-entry]")).toHaveLength(5);
  });
});

describe("words", () => {
  const words4 = (lang: "te" | "hi" | "kn") => Object.fromEntries(Object.entries(appDict(lang) as Record<string, string>).filter(([k]) => k.startsWith("jobs.sell.") || k.startsWith("catalogue.colour.")));
  it.each(["te", "hi", "kn"] as const)("%s: every style draws without a raw key, with Indian script", async (lang) => {
    for (const style of SELL_STYLES) {
      section(style, { w: words4(lang) });
      expect(document.body.textContent, `${lang} ${style}`).not.toMatch(/jobs\.sell\./);
      expect(document.body.textContent).toMatch(/[ఀ-౿ऀ-ॿಀ-೿]/);
      fireEvent.click(document.querySelector('[data-action="add"]') as HTMLElement);
      await screen.findByRole("dialog");
      expect(document.body.textContent, `${lang} ${style} sheet`).not.toMatch(/jobs\.sell\./);
      cleanup();
    }
  });
  it("no word of this page or its import belongs to the saree trade alone: a hardware shop and a salon read them too (owner's walkthrough, 23 Dec)", () => {
    const TRADE = { en: /saree|\bsari|silk|fabric|border|zari|blouse|textile/i, te: /చీర|ఫ్యాబ్రిక్|బార్డర్/, hi: /साड़ी|साड़ि|फ़ैब्रिक|बॉर्डर/, kn: /ಸೀರೆ|ಫ್ಯಾಬ್ರಿಕ್|ಬಾರ್ಡರ್/ } as const;
    for (const l of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(l) as Record<string, string>;
      expect(Object.keys(d).filter((k) => /^(jobs\.sell|wls|it)\./.test(k) && TRADE[l].test(d[k])), l).toEqual([]);
    }
  });
  it("every jobs.sell.* key has all four languages", () => {
    const keys = Object.keys(dict).filter((k) => k.startsWith("jobs.sell."));
    expect(keys.length).toBeGreaterThan(150);
    for (const lang of ["te", "hi", "kn"] as const) {
      const d = appDict(lang) as Record<string, string>;
      for (const k of keys) expect(d[k], `${lang} ${k}`).toBeTruthy();
    }
  });
  it("the sentences keep their {slots} in every language (a sentence with a slot missing would lose a choice)", () => {
    const slots = (s: string) => [...s.matchAll(/\{([a-z0-9]+)\}/g)].map((m) => m[1]).sort();
    for (const k of Object.keys(dict).filter((x) => x.startsWith("jobs.sell."))) for (const lang of ["te", "hi", "kn"] as const) expect(slots((appDict(lang) as Record<string, string>)[k]), `${lang} ${k}`).toEqual(slots(dict[k]));
  });
});

void EMPTY;

describe("a real workspace: the reading call, the writes with a client-side id, the Security link", () => {
  const svc = (over: Record<string, unknown> = {}) => ({ name: "Haircut", minutes: 30, price_paise: 20_000, price_from: false, booking: "any_day", place: null, ...over });
  const reading = (rows: Record<string, unknown>[], notes: { code: string; row?: number }[] = [], unclear = false) => ({ ok: true as const, data: parseSellReading({ style: "services", drafts: rows, unclear, notes }, "services") });
  const say = async (text: string) => {
    fireEvent.click(screen.getByText("Say it"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Tell me what you sell"), { target: { value: text } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show what you understood" }));
    return dialog;
  };
  it("Say it asks the reading call with the words as they are (not the closed-word parser) and draws the drafts and the notes in plain words", async () => {
    const a = actions({ read: vi.fn(async () => reading([svc(), svc({ name: "Facial", price_paise: null })], [{ code: "price_missing", row: 2 }])) });
    section("services", { actions: a, live: true });
    const dialog = await say("haircut 200, facial");
    expect(await within(dialog).findByText("Haircut")).toBeInTheDocument();
    expect(a.read).toHaveBeenCalledWith("services", { kind: "talk", text: "haircut 200, facial" });
    expect(a.understand).not.toHaveBeenCalled();
    expect(within(dialog).getByText(/Row 2: No price was said/)).toBeInTheDocument();
    expect(document.querySelectorAll('[data-part="understood"] li')).toHaveLength(2 + 1);
  });
  const photoOf = async (style: SellStyle, file: File, over: Partial<SellActions>) => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000bb" }) })));
    const a = actions(over);
    section(style, { actions: a, live: true });
    fireEvent.click(document.querySelector('[data-way="sheet"]') as HTMLElement);
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [file] } });
    await waitFor(() => expect(dialog.querySelector('[data-part="understood"]')).not.toBeNull());
    vi.unstubAllGlobals();
    return { a, dialog };
  };
  const rowsRead = () => reading([svc(), svc({ name: "Facial", price_paise: 50_000 }), svc({ name: "Shave", price_paise: 8_000 })]);
  it("prices read from a PDF or a photo: one question for the whole list, and Save waits for it", async () => {
    const { a, dialog } = await photoOf("services", new File(["%PDF"], "rates.pdf", { type: "application/pdf" }), { read: vi.fn(async () => rowsRead()) });
    expect(within(dialog).getByText("Are these 3 prices right?")).toBeInTheDocument();
    expect(within(dialog).queryByText(/Is that the price/)).toBeNull();
    for (const p of ["₹200", "₹500", "₹80"]) expect(within(dialog).getByText(p)).toBeInTheDocument();
    expect(within(dialog).getAllByRole("button", { name: /^Change: / })).toHaveLength(3);
    expect(within(dialog).getByRole("button", { name: "Save all" })).toBeDisabled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
    expect(within(dialog).queryByText("Are these 3 prices right?")).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Save all" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(3));
  });
  it("several prices the owner said: one question under the whole list, with every name in full and every price above it", async () => {
    const long = "Bridal makeup with hair, saree draping and jewellery setting at the wedding hall";
    const a = actions({ read: vi.fn(async () => reading([svc(), svc({ name: long, price_paise: 600_000 })])) });
    section("services", { actions: a, live: true });
    const dialog = await say("Haircut 200\nBridal makeup 6000");
    const ask = await within(dialog).findByText("Are these 2 prices right?");
    expect(within(dialog).queryByText(/Is that the price/)).toBeNull();
    for (const shown of ["Haircut", long, "₹200", "₹6,000"]) expect(within(dialog).getByText(shown).compareDocumentPosition(ask) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(dialog).getByText(long).className).not.toContain("line-clamp");
    expect(within(dialog).getAllByRole("button", { name: /^Change: / })).toHaveLength(2);
    expect(within(dialog).getByRole("button", { name: "Save all" })).toBeDisabled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save all" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(2));
  });
  it.each(["said", "photo"])("15 prices (%s): the owner starts at the top of the list, never at Yes, all below it", async (how) => {
    const rows = Array.from({ length: 15 }, (_, i) => svc({ name: `Service ${i + 1}`, price_paise: 10_000 * (i + 1) }));
    const read = vi.fn(async () => reading(rows));
    let dialog: HTMLElement;
    if (how === "photo") ({ dialog } = await photoOf("services", new File(["x"], "rates.jpg", { type: "image/jpeg" }), { read }));
    else {
      section("services", { actions: actions({ read }), live: true });
      dialog = await say("fifteen services");
    }
    const ask = await within(dialog).findByText("Are these 15 prices right?");
    const scroll = dialog.querySelector('[data-part="sell-scroll"]') as HTMLElement;
    const title = within(dialog).getByRole("heading", { name: "I understood" });
    await waitFor(() => expect(title).toHaveFocus());
    expect(scroll.scrollTop).toBe(0);
    expect(scroll.contains(title)).toBe(false); // (the heading stays put above the part that scrolls)
    expect(ask.closest('[data-part="heard-price"]')).not.toHaveFocus();
    // back from Change, wherever the sheet had been scrolled to: at the top again
    scroll.scrollTop = 900;
    fireEvent.click(within(dialog).getByRole("button", { name: "Change: 15" }));
    fireEvent.change(within(dialog).getByLabelText("Price in rupees"), { target: { value: "550" } });
    (document.activeElement as HTMLElement | null)?.blur();
    fireEvent.click(within(dialog).getByRole("button", { name: "Save service" }));
    await within(dialog).findByText("Are these 14 prices right?");
    await waitFor(() => expect(within(dialog).getByRole("heading", { name: "I understood" })).toHaveFocus());
    expect(scroll.scrollTop).toBe(0);
  });
  it("a price for a whole amount (half a kilo) is not asked and gets no simple unit choice: the owner writes the price of one", async () => {
    const draft = (name: string, over: object) => ({ name, moq: 1, rates: [{ from_qty: 1, rate_paise: 125_000 }], good_until: null, ...over });
    const data = parseSellReading({ style: "pricelist", drafts: [draft("Rice", { unit_said: "half kg", whole_amount: true }), draft("Cement", { unit: "bag" })], unclear: false, notes: [], left: ["Sand 2000 to 2200 per tonne"] }, "pricelist");
    const a = actions({ read: vi.fn(async () => ({ ok: true as const, data })) });
    section("pricelist", { actions: a, live: true });
    const dialog = await say("Rice 1250 per half kg\nCement 1250 per bag\nSand 2000 to 2200 per tonne");
    expect(await within(dialog).findByText(/This price is for “half kg”, all of it/)).toBeInTheDocument();
    expect(dialog.querySelector('[data-part="left-out"]')).toHaveTextContent("I left out: Sand 2000 to 2200 per tonne");
    expect(within(dialog).queryByRole("combobox")).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes" })); // the cement's own price
    fireEvent.click(within(dialog).getByRole("button", { name: "Save all" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    expect(vi.mocked(a.save).mock.calls[0][2]).toMatchObject({ name: "Cement", unit: "bag" });
    fireEvent.click(await within(dialog).findByRole("button", { name: "Change" }));
    expect(within(dialog).getByText(/This price is for “half kg”, all of it/)).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Rate in rupees")).toHaveValue("");
    expect((within(dialog).getByLabelText("Counted in") as HTMLSelectElement).value).toBe("");
  });
  it("Change on one row of it: its price is typed; the others are still asked when the list comes back", async () => {
    const { a, dialog } = await photoOf("services", new File(["x"], "rates.jpg", { type: "image/jpeg" }), { read: vi.fn(async () => rowsRead()), save: vi.fn(async (_s, _i, _f, x) => ({ ok: true as const, data: { entry: { ...rowsRead().data.entries[1], id: x?.freshId ?? "x" }, photosPath: null, note: null } })) });
    fireEvent.click(within(dialog).getByRole("button", { name: "Change: 2" }));
    expect(within(dialog).getByLabelText("Price in rupees")).toHaveValue("");
    fireEvent.change(within(dialog).getByLabelText("Price in rupees"), { target: { value: "550" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save service" }));
    expect(await within(dialog).findByText("Are these 2 prices right?")).toBeInTheDocument();
    expect(a.save).toHaveBeenCalledWith("services", null, expect.objectContaining({ name: "Facial", price: "550" }), expect.anything());
    expect(within(dialog).getByRole("button", { name: "Save all" })).toBeDisabled();
  });
  it("a normal sheet is read exactly and is not asked", async () => {
    const { dialog } = await photoOf("services", new File(["Name,Price"], "rates.csv", { type: "text/csv" }), { read: vi.fn(async () => rowsRead()) });
    expect(within(dialog).queryByText(/prices right|Is that the price/)).toBeNull();
    expect(within(dialog).getByRole("button", { name: "Save all" })).toBeEnabled();
  });
  it("a price that cannot be saved is not asked: the reason stands on its row", async () => {
    const { dialog } = await photoOf("services", new File(["x"], "rates.jpg", { type: "image/jpeg" }), { read: vi.fn(async () => reading([svc(), svc({ name: "Full package", price_paise: 150_000_000 })])) });
    expect(dialog.querySelector('[data-part="price-problem"]')).toHaveTextContent("The highest price I can save here is ₹10,00,000");
    expect(within(dialog).getByText("₹200. Is that the price?")).toBeInTheDocument();
  });
  it("what the assistant left out of the owner's words is named", async () => {
    section("services", { actions: actions({ read: vi.fn(async () => reading([svc()])) }), live: true });
    const dialog = await say("Haircut 30 minutes 200 rupees, beard trim 100");
    await waitFor(() => expect(dialog.querySelector('[data-part="left-out"]')).toHaveTextContent("I left out: beard trim 100"));
  });
  it("after Save the words left out are back in the box, one part a line, and nothing else", async () => {
    const out = reading([svc()]);
    const a = actions({ read: vi.fn(async () => ({ ...out, data: { ...out.data, left: ["Facial 300 to 400", "Shave 2 for 80"] } })) });
    section("services", { actions: a, live: true });
    const dialog = await say("Haircut 200, Facial 300 to 400\nShave 2 for 80");
    fireEvent.click(await within(dialog).findByRole("button", { name: "Yes" }));
    await waitFor(() => expect(within(dialog).getByRole("heading", { name: "I understood" })).toHaveFocus());
    fireEvent.click(dialog.querySelector('[data-action="save-all"]') as HTMLElement);
    await waitFor(() => expect(dialog.querySelector('[data-part="say-again"]')).toHaveTextContent("Saved. I left out these words. Please correct them. Put each item on its own line, or a comma between them."));
    expect(a.save).toHaveBeenCalledTimes(1);
    expect(dialog.querySelector("textarea")).toHaveValue("Facial 300 to 400\nShave 2 for 80");
    expect(dialog.querySelector("textarea")).toHaveFocus();
  });
  it("the words that came back alone are read, and after their Save the sheet closes", async () => {
    const first = reading([svc()]);
    const read = vi.fn().mockResolvedValueOnce({ ...first, data: { ...first.data, left: ["Parking 500"] } }).mockResolvedValueOnce(reading([svc({ name: "Parking", price_paise: 50_000 })]));
    const a = actions({ read });
    section("services", { actions: a, live: true });
    const dialog = await say("Haircut 200\nParking 500");
    const yesAndSave = async () => {
      fireEvent.click(await within(dialog).findByRole("button", { name: "Yes" }));
      await waitFor(() => expect(within(dialog).getByRole("heading", { name: "I understood" })).toHaveFocus());
      fireEvent.click(dialog.querySelector('[data-action="save-all"]') as HTMLElement);
    };
    await yesAndSave();
    await waitFor(() => expect(dialog.querySelector("textarea")).toHaveValue("Parking 500"));
    fireEvent.submit(dialog.querySelector('form[data-part="say"]') as HTMLElement);
    await waitFor(() => expect(read).toHaveBeenLastCalledWith("services", { kind: "talk", text: "Parking 500" }));
    await yesAndSave();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(a.save).toHaveBeenCalledTimes(2);
  });
  it("nothing could be read: how to write it, and the words that were left out", async () => {
    const out = reading([], [], true);
    section("services", { actions: actions({ read: vi.fn(async () => ({ ...out, data: { ...out.data, left: ["Haircut 200 facial 500"] } })) }), live: true });
    const dialog = await say("Haircut 200 facial 500");
    expect(await within(dialog).findByText("Put each item on its own line, or a comma between them. I left out: Haircut 200 facial 500")).toBeInTheDocument();
    expect(dialog.querySelector("textarea")).toHaveValue("Haircut 200 facial 500");
  });
  it("Save all sends each complete draft with its own id; a draft with no price stays on the card (a price is never guessed)", async () => {
    const out = reading([svc(), svc({ name: "Facial", price_paise: null })], [{ code: "price_missing", row: 2 }]);
    const a = actions({ read: vi.fn(async () => out) });
    section("services", { actions: a, live: true });
    const dialog = await say("haircut 200, facial");
    expect(await within(dialog).findByRole("button", { name: "Save all" })).toBeDisabled(); // the assistant heard ₹200: a question first
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save all" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    expect(a.save).toHaveBeenCalledWith("services", null, expect.objectContaining({ name: "Haircut", price: "200" }), { freshId: out.data.entries[0].id });
    expect(await within(dialog).findByText(/Some are not complete yet/)).toBeInTheDocument();
    expect(within(dialog).getByText("Facial")).toBeInTheDocument();
    expect(within(dialog).queryByText("Haircut")).toBeNull();
  });
  it("words it could not understand: the sentence says so and keeps the box", async () => {
    const a = actions({ read: vi.fn(async () => reading([], [], true)) });
    section("services", { actions: a, live: true });
    const dialog = await say("blah blah");
    expect(await within(dialog).findByText(/I could not understand that/)).toBeInTheDocument();
  });
  it("products keep the closed-word Say it (the reading call is for the other four styles)", async () => {
    const a = actions();
    section("products", { actions: a, live: true });
    await say("Cotton towel, 250 rupees, blue, 10 in stock");
    await waitFor(() => expect(a.understand).toHaveBeenCalled());
    expect(a.read).not.toHaveBeenCalled();
  });
  it("a file that is too big or of a wrong kind is refused in plain words before anything goes up", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const a = actions();
    section("services", { actions: a, live: true });
    fireEvent.click(screen.getByText("Photograph a price list"));
    const dialog = await screen.findByRole("dialog");
    const input = dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement;
    const big = new File(["x"], "shelf.jpg", { type: "image/jpeg" });
    Object.defineProperty(big, "size", { value: 16 * 1024 * 1024 });
    fireEvent.change(input, { target: { files: [big] } });
    expect(await within(dialog).findByText(/too big/)).toBeInTheDocument();
    fireEvent.change(input, { target: { files: [new File(["x"], "notes.docx")] } });
    expect(await within(dialog).findByText(/photos, PDFs and sheets/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(a.read).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
  it("a photo goes up through the sheet's own route, then the reading call asks for kind photo with the file id", async () => {
    const fetchMock = vi.fn((...args: unknown[]) => Promise.resolve({ args, json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000bb" }) }));
    vi.stubGlobal("fetch", fetchMock);
    const a = actions({ read: vi.fn(async () => reading([svc()])) });
    section("services", { actions: a, live: true });
    fireEvent.click(screen.getByText("Photograph a price list"));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [new File(["x"], "shelf.jpg", { type: "image/jpeg" })] } });
    expect(await within(dialog).findByText("Haircut")).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe(`${BASE}/what-you-sell/upload?name=shelf.jpg`);
    expect(a.read).toHaveBeenCalledWith("services", { kind: "photo", fileId: "5e110009-0000-4000-8000-0000000000bb" });
    vi.unstubAllGlobals();
  });
  it("the same new entry sent again after a failure carries the SAME id (a retry, never a second row)", async () => {
    const save = vi.fn()
      .mockResolvedValueOnce({ ok: false as const, kind: "unavailable" as const, error: "Busy." })
      .mockImplementation(async (style: SellStyle, id: string | null, form: SellForm[SellStyle], extra?: { freshId?: string }) => {
        const built = buildEntry(style, id ?? extra?.freshId ?? "x", form, null, true);
        if (!built.ok) throw new Error("form");
        return { ok: true as const, data: { entry: built.entry, photosPath: null, note: null } };
      });
    section("services", { actions: actions({ save }), live: true });
    fireEvent.click(screen.getByRole("button", { name: "Add a service" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "Facial" } });
    fireEvent.change(within(dialog).getByLabelText("Price in rupees"), { target: { value: "700" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save service" }));
    expect(await within(dialog).findByText("Busy.")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Save service" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    expect(save.mock.calls[0][3]).toEqual(save.mock.calls[1][3]);
    expect(save.mock.calls[0][3].freshId).toMatch(UUID);
  });
  it("a price change that needs the second step shows the way to Security", async () => {
    const save = vi.fn(async () => ({ ok: false as const, kind: "mfa" as const, mfa: true, error: "Saving needs your two-step code first." }));
    section("services", { actions: actions({ save }), live: true });
    fireEvent.click(screen.getByRole("button", { name: "Add a service" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "Facial" } });
    fireEvent.change(within(dialog).getByLabelText("Price in rupees"), { target: { value: "700" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save service" }));
    expect(await within(dialog).findByText("Saving needs your two-step code first.")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Open Security" })).toHaveAttribute("href", "/app/security");
  });
  it("changing a course carries its seats as they are (the owner's own count), so a rename does not reset them", async () => {
    const a = actions();
    section("courses", { actions: a, live: true });
    fireEvent.click(document.querySelector('[data-entry] button') as HTMLElement);
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "NEET crash batch" } });
    fireEvent.click(within(dialog).getByRole("button", { name: /^Save/ }));
    await waitFor(() => expect(a.save).toHaveBeenCalled());
    expect((a.save as ReturnType<typeof vi.fn>).mock.calls[0][3]).toEqual({ course: { seats: { state: "left", count: 6 }, total: 30 } });
  });
  it("Remove asks twice (a tap, then a tap again), calls remove, and the row goes", async () => {
    const a = actions();
    section("services", { actions: a, live: true });
    fireEvent.click(document.querySelector('[data-entry] button') as HTMLElement);
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove this" }));
    expect(a.remove).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Tap again to remove it" }));
    await waitFor(() => expect(a.remove).toHaveBeenCalledWith("services", expect.stringMatching(/^5e11000/)));
    await waitFor(() => expect(document.querySelectorAll("[data-entry]")).toHaveLength(3));
  });
  it("products have no Remove (the old catalogue page keeps that)", async () => {
    section("products", { actions: actions(), live: true });
    fireEvent.click(document.querySelector('[data-entry] button') as HTMLElement);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("button", { name: "Remove this" })).toBeNull();
  });
  it("a service with no fixed time (a gym membership) is drawn with no minutes and saved with minutes empty", () => {
    const entries = parseSellList({ style: "services", items: [{ id: "5e110002-0000-4000-8000-000000000077", name: "Monthly membership", minutes: null, price_paise: 150_000, price_from: false, booking: "any_day", place: null }] }, "services");
    section("services", { entries });
    expect(document.querySelector("[data-entry]")?.textContent).toContain("Monthly membership");
    expect(document.querySelector("[data-entry]")?.textContent).not.toMatch(/minutes|hour/);
    const built = buildEntry("services", "5e110002-0000-4000-8000-000000000077", { ...EMPTY.services, name: "Monthly membership", minutes: "", price: "1500" }, null, true);
    expect(built).toMatchObject({ ok: true, entry: { minutes: null, pricePaise: 150_000 } });
  });
});

describe("a saree shop's price list: Import a sheet reads it, shows a table to check, and adds only what is ready (26 Nov 2026)", () => {
  const CSV_TEXT = readFileSync(path.resolve(__dirname, "../../../../lib/sell/__fixtures__/sarees.csv"), "utf8");
  const fileOf = (name: string, text: string, type = "text/csv") => {
    const f = new File([text], name, { type });
    if (typeof f.text !== "function") Object.defineProperty(f, "text", { value: async () => text });
    return f;
  };
  const open = async (a: SellActions) => {
    section("products", { actions: a, live: true });
    fireEvent.click(screen.getByText("Import a sheet"));
    return (await screen.findByRole("dialog")) as HTMLElement;
  };
  const pickFile = (dialog: HTMLElement, file: File) => fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [file] } });

  it("a CSV: a table of every row with one plain status each, the counts, and nothing saved yet", async () => {
    const a = actions();
    const dialog = await open(a);
    expect(within(dialog).getByText(/an Excel or CSV file, a PDF, or a photo of the list/)).toBeInTheDocument();
    pickFile(dialog, fileOf("sarees.csv", CSV_TEXT));
    expect(await within(dialog).findByText("We read 10 rows from sarees.csv. Fix what is marked, then add them.")).toBeInTheDocument();
    const counts = dialog.querySelector('[data-part="import-counts"]') as HTMLElement;
    expect(counts).toHaveTextContent("7 ready");
    expect(counts).toHaveTextContent("2 need a look");
    expect(counts).toHaveTextContent("1 left out (same name twice)");
    expect(dialog.querySelectorAll("[data-row]")).toHaveLength(10);
    expect(within(dialog).getByText("Price?")).toBeInTheDocument();
    expect(within(dialog).getByText("Write the price as a number, like 24,500")).toBeInTheDocument();
    expect(within(dialog).getByText("Same name twice: left out")).toBeInTheDocument();
    expect(within(dialog).getByText("Nothing is added until you press the button.")).toBeInTheDocument();
    expect(a.save).not.toHaveBeenCalled();
    expect(a.read).not.toHaveBeenCalled(); // an Excel or CSV file is read in the browser, never sent
  });
  it("fixing a price or removing a row changes the counts at once; the button says how many it adds, and adds them one by one", async () => {
    const a = actions();
    const dialog = await open(a);
    pickFile(dialog, fileOf("sarees.csv", CSV_TEXT));
    await within(dialog).findByText(/We read 10 rows/);
    const rows = [...dialog.querySelectorAll("[data-row]")];
    const chanderi = rows.find((r) => (r.querySelector("input") as HTMLInputElement).value === "Chanderi plain") as HTMLElement;
    fireEvent.change(chanderi.querySelectorAll("input")[1], { target: { value: "2,500" } });
    const noPrice = rows.find((r) => (r.querySelector("input") as HTMLInputElement).value === "Cotton saree daily wear") as HTMLElement;
    fireEvent.click(within(noPrice).getByRole("button", { name: /Remove row/ }));
    expect(dialog.querySelector('[data-part="import-counts"]')).toHaveTextContent("8 ready");
    const add = within(dialog).getByRole("button", { name: "Add 8 products" });
    fireEvent.click(add);
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(8));
    const first = (a.save as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(first[0]).toBe("products");
    expect(first[2]).toMatchObject({ name: "Kanchi pattu bridal red", price: "24500", colours: ["red"], stock: "in_stock", count: "5" });
    expect(first[3]).toMatchObject({ fabric: "kanchi_pattu" });
    expect(await within(dialog).findByText("8 products added.")).toBeInTheDocument();
    expect(within(dialog).getByText("Customers do not see these in the catalogue yet. Open each one, add a photo, then press Show to customers.")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Add photos" })).toHaveAttribute("href", `${BASE}/catalogue`);
  });
  it("a refusal stops the run, says why, and keeps the rows that were not added", async () => {
    const save = vi.fn().mockResolvedValueOnce({ ok: true as const, data: { entry: entriesOf("products")[0], photosPath: null, note: null } }).mockResolvedValue({ ok: false as const, kind: "invalid" as const, error: "Busy. Try again in a minute." });
    const dialog = await open(actions({ save }));
    pickFile(dialog, fileOf("sarees.csv", CSV_TEXT));
    await within(dialog).findByText(/We read 10 rows/);
    fireEvent.click(within(dialog).getByRole("button", { name: "Add 7 products" }));
    expect(await within(dialog).findByText("Busy. Try again in a minute.")).toBeInTheDocument();
    expect(save).toHaveBeenCalledTimes(2);
    expect(dialog.querySelectorAll('[data-row="ok"]')).toHaveLength(6); // one was added; six wait (the second "Kanchi pattu bridal red" stays left out: that saree was added)
  });
  it("an Excel file (.xlsx) is read in the browser and gives the same rows as the CSV", async () => {
    const xlsx = readFileSync(path.resolve(__dirname, "../../../../lib/sell/__fixtures__/sarees.xlsx"));
    const f = new File([xlsx], "sarees.xlsx");
    Object.defineProperty(f, "arrayBuffer", { value: async () => xlsx.buffer.slice(xlsx.byteOffset, xlsx.byteOffset + xlsx.byteLength) });
    const dialog = await open(actions());
    pickFile(dialog, f);
    expect(await within(dialog).findByText(/We read 10 rows from sarees.xlsx/)).toBeInTheDocument();
    expect(dialog.querySelector('[data-part="import-counts"]')).toHaveTextContent("7 ready");
  });
  it("an old .xls, an empty file, a header with no rows and a file that is not a list each say what to do, in plain words", async () => {
    const dialog = await open(actions());
    pickFile(dialog, fileOf("old.xls", "x", "application/vnd.ms-excel"));
    expect(await within(dialog).findByText(/Old Excel files \(\.xls\) cannot be read/)).toBeInTheDocument();
    pickFile(dialog, fileOf("empty.csv", " \n"));
    expect(await within(dialog).findByText("That file has nothing in it.")).toBeInTheDocument();
    pickFile(dialog, fileOf("head.csv", "Name,Price\n"));
    expect(await within(dialog).findByText(/We could not find any products in that/)).toBeInTheDocument();
  });
  it("a PDF or a photo goes up and the products reading turns it into the same table, the unsure rows marked; every refusal is one plain sentence", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000bb" }) })));
    const readProducts = vi.fn(async () => ({
      ok: true as const,
      data: { drafts: [{ name: "Banarasi georgette", pricePaise: 980_000, unit: null, notes: null, confidence: "high" as const }, { name: "Soft silk blue", pricePaise: 620_000, unit: null, notes: "smudged", confidence: "low" as const }, { name: "Cotton daily", pricePaise: null, unit: null, notes: null, confidence: "medium" as const }], unclear: false, notes: [{ code: "price_missing" as const, row: 3 }], readBy: "ai_vision" as const, pages: 1 },
    }));
    const a = actions({ readProducts });
    const dialog = await open(a);
    pickFile(dialog, new File(["%PDF"], "list.pdf", { type: "application/pdf" }));
    expect(await within(dialog).findByText(/We read 3 rows from list.pdf/)).toBeInTheDocument();
    expect(readProducts).toHaveBeenCalledWith("5e110009-0000-4000-8000-0000000000bb");
    expect(a.read).not.toHaveBeenCalled();
    expect(within(dialog).getByText(/Read from the picture by the assistant. It can misread/)).toBeInTheDocument();
    const rows = [...dialog.querySelectorAll("[data-row]")] as HTMLElement[];
    expect(rows[0]).not.toHaveAttribute("data-unsure"); // a sure row is not marked
    expect(rows[1]).toHaveAttribute("data-unsure", "true");
    expect(within(rows[1]).getByText(/Please check this one/)).toBeInTheDocument();
    expect(within(rows[2]).getByText("Price?")).toBeInTheDocument(); // a draft with no price needs one
    // an unsure row is a question too, and only the sure one is ready
    expect(dialog.querySelector('[data-part="import-counts"]')).toHaveTextContent("1 to check");
    const status = (i: number) => dialog.querySelectorAll('[data-part="row-status"]')[i];
    expect(within(dialog).getAllByText(/Is that the price/)).toHaveLength(1);
    expect(within(rows[1]).getByText("₹6,200. Is that the price?")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Add 1 product" })).toBeEnabled();
    fireEvent.change(rows[1].querySelectorAll("input")[0], { target: { value: "Soft silk sky blue" } }); // the name alone does not answer it
    expect(within(rows[1]).getByText("₹6,200. Is that the price?")).toBeInTheDocument();
    fireEvent.change(rows[1].querySelectorAll("input")[1], { target: { value: "6,300" } });
    expect(status(1)).toHaveTextContent("Ready");
    expect(dialog.querySelectorAll("[data-unsure]")).toHaveLength(0);
    cleanup();
    for (const [kind, error] of [["unavailable", "Reading a PDF or a photo of a list is not switched on for your shop yet. Save the list as an Excel or CSV file, or add sarees one by one."], ["invalid", "We cannot read HEIC photos. Share the photo as a JPG and try again."], ["unavailable", "Today's reading limit is used. Try again tomorrow, or use an Excel or CSV file."]] as const) {
      const off = actions({ readProducts: vi.fn(async () => ({ ok: false as const, kind, error })) as never });
      const d2 = await open(off);
      pickFile(d2, new File(["x"], "list.jpg", { type: "image/jpeg" }));
      expect(await within(d2).findByText(error)).toBeInTheDocument();
      cleanup();
    }
    vi.unstubAllGlobals();
  });
});

describe("importing into the list the owner chooses (26 Nov 2026)", () => {
  const CSV_TEXT = "Name,Price\nCotton blue,1450\nGeorgette maroon,\n";
  const TARGETS = [
    { id: "11111111-1111-4111-8111-111111111111", name: "Dress materials", priceKey: "retail", categoryKey: "category", categoryChoices: ["Silk", "Cotton"] },
    { id: "22222222-2222-4222-8222-222222222222", name: "Blouses", priceKey: "price", categoryKey: null, categoryChoices: [] },
  ];
  const open = async (a: SellActions) => {
    render(<SellSection style="products" entries={entriesOf("products")} words={words} base={BASE} actions={a} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} targets={TARGETS} />);
    fireEvent.click(screen.getByText("Import a sheet"));
    return (await screen.findByRole("dialog")) as HTMLElement;
  };
  it("asks where first (his products or one of his lists): no file can be chosen until he has", async () => {
    const dialog = await open(actions());
    const group = within(dialog).getByRole("radiogroup", { name: "Add them to which list?" });
    expect([...group.querySelectorAll('[role="radio"]')].map((r) => r.textContent)).toEqual(["Your products", "Dress materials", "Blouses"]);
    expect(within(dialog).getByText("Choose a list first.")).toBeInTheDocument();
    expect(dialog.querySelector('[data-part="pick-file"]')).toBeDisabled();
    fireEvent.click(within(group).getByRole("radio", { name: "Dress materials" }));
    expect(dialog.querySelector('[data-part="pick-file"]')).not.toBeDisabled();
  });
  it("a file for a list goes up, is read by the list's reading, shows the check table, and the checked rows are saved into THAT list with the Category given to rows with none", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000bb" }) })));
    const previewList = vi.fn(async () => ({ ok: true as const, data: { unclear: false, rows: [{ name: "Cotton blue", cells: { retail: 145000, category: "Cotton", lining: "Satin" } }, { name: "Georgette maroon", cells: { retail: null } }] as { name: string; cells: Record<string, string | number | boolean | null> }[] } }));
    const commitList = vi.fn(async () => ({ ok: true as const, data: { created: 2, updated: 0 } }));
    const a = actions({ previewList, commitList });
    const dialog = await open(a);
    fireEvent.click(within(dialog).getByRole("radio", { name: "Dress materials" }));
    const f = new File([CSV_TEXT], "dress.csv", { type: "text/csv" });
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [f] } });
    expect(await within(dialog).findByText("Adding to Dress materials")).toBeInTheDocument();
    expect(previewList).toHaveBeenCalledWith("11111111-1111-4111-8111-111111111111", "5e110009-0000-4000-8000-0000000000bb");
    expect(a.readProducts).not.toHaveBeenCalled();
    expect(a.save).not.toHaveBeenCalled(); // nothing goes to the saree catalogue
    const rows = [...dialog.querySelectorAll("[data-row]")] as HTMLElement[];
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveAttribute("data-row", "ok"); // a price is optional in a list
    expect((rows[0].querySelectorAll("input")[1] as HTMLInputElement).value).toBe("1450");
    fireEvent.change(within(dialog).getByLabelText("Category for rows that have none"), { target: { value: "Silk" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add 2 products" }));
    await waitFor(() => expect(commitList).toHaveBeenCalledTimes(1));
    expect(commitList).toHaveBeenCalledWith("11111111-1111-4111-8111-111111111111", [
      { name: "Cotton blue", cells: { lining: "Satin", category: "Cotton", retail: 145000 } },
      { name: "Georgette maroon", cells: { category: "Silk" } },
    ]);
    expect(await within(dialog).findByText("2 items added to Dress materials.")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Open Dress materials" })).toHaveAttribute("href", `${BASE}/what-you-sell/lists/11111111-1111-4111-8111-111111111111`);
    vi.unstubAllGlobals();
  });
  it("a photo or a PDF into a list: every price is shown and asked in ONE question; a changed one counts at once; Add waits", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000bb" }) })));
    const row = (name: string, retail: number | null, more: Record<string, number> = {}) => ({ name, cells: { retail, ...more } as Record<string, string | number | boolean | null> });
    const previewList = vi.fn(async () => ({ ok: true as const, data: { unclear: false, rows: [row("Cotton blue", 145_000, { wholesale: 120_000 }), row("Georgette", 98_000), row("Silk", null)] } }));
    const commitList = vi.fn(async () => ({ ok: true as const, data: { created: 3, updated: 0 } }));
    render(<SellSection style="products" entries={entriesOf("products")} words={words} base={BASE} actions={actions({ previewList, commitList })} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} targets={[{ ...TARGETS[0], otherPrices: [{ key: "wholesale", label: "Wholesale" }] }]} />);
    fireEvent.click(screen.getByText("Import a sheet"));
    const dialog = (await screen.findByRole("dialog")) as HTMLElement;
    fireEvent.click(within(dialog).getByRole("radio", { name: "Dress materials" }));
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [new File(["%PDF"], "dress.pdf", { type: "application/pdf" })] } });
    expect(await within(dialog).findByText("Are these 3 prices right?")).toBeInTheDocument();
    expect(within(dialog).queryByText(/Is that the price/)).toBeNull();
    expect(dialog.querySelectorAll('[data-row="confirm"]')).toHaveLength(2);
    expect(dialog.querySelector('[data-part="row-note"]')).toHaveTextContent("Wholesale ₹1,200");
    expect(within(dialog).getByRole("button", { name: "Add 1 product" })).toBeEnabled(); // (the one without a price)
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Add 3 products" }));
    await waitFor(() => expect(commitList).toHaveBeenCalledWith(TARGETS[0].id, [{ name: "Cotton blue", cells: { wholesale: 120_000, retail: 145_000 } }, { name: "Georgette", cells: { retail: 98_000 } }, { name: "Silk", cells: {} }]));
    vi.unstubAllGlobals();
  });
  it("two price columns from a photo: with only Retail corrected, Wholesale is still asked, and both are named", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ json: async () => ({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000bb" }) })));
    const previewList = vi.fn(async () => ({ ok: true as const, data: { unclear: false, rows: [{ name: "Cotton blue", cells: { retail: 145_000, wholesale: 120_000 } }] } }));
    const commitList = vi.fn(async () => ({ ok: true as const, data: { created: 1, updated: 0 } }));
    render(<SellSection style="products" entries={entriesOf("products")} words={words} base={BASE} actions={actions({ previewList, commitList })} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} targets={[{ ...TARGETS[0], priceLabel: "Retail", otherPrices: [{ key: "wholesale", label: "Wholesale" }] }, ...TARGETS.slice(1)]} />);
    fireEvent.click(screen.getByText("Import a sheet"));
    const dialog = (await screen.findByRole("dialog")) as HTMLElement;
    fireEvent.click(within(dialog).getByRole("radio", { name: "Dress materials" }));
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [new File(["x"], "dress.pdf", { type: "application/pdf" })] } });
    expect(await within(dialog).findByText("Retail ₹1,450 · Wholesale ₹1,200. Are these prices right?")).toBeInTheDocument();
    fireEvent.change(dialog.querySelector('[data-cell="price"]') as HTMLInputElement, { target: { value: "1500" } });
    expect(within(dialog).getByText("Retail ₹1,500 · Wholesale ₹1,200. Are these prices right?")).toBeInTheDocument();
    expect(dialog.querySelector('[data-action="import-add"]')).toBeDisabled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Add 1 product" }));
    await waitFor(() => expect(commitList).toHaveBeenCalledWith(TARGETS[0].id, [{ name: "Cotton blue", cells: { wholesale: 120_000, retail: 150_000 } }]));
    vi.unstubAllGlobals();
  });
  it("the price list for quotes is imported from here too (one import, owner 23 Dec); a business without quotes, and the photo reading, do not show it", () => {
    const at = (way: string, href?: string | null) => {
      cleanup();
      render(<SellSection style="products" entries={entriesOf("products")} words={words} base={BASE} actions={actions()} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} priceListHref={href} />);
      fireEvent.click(document.querySelector(`[data-way="${way}"]`) as HTMLElement);
      return screen.queryByRole("link", { name: "Import it as a price list (CSV)" });
    };
    expect(at("sheet", `${BASE}/price-list`)).toHaveAttribute("href", `${BASE}/price-list`);
    expect(at("sheet")).toBeNull();
    expect(at("photos", `${BASE}/price-list`)).toBeNull();
  });
  it("a hardware shop's import, from the choice of list to the last button, speaks of products, never of sarees", async () => {
    const targets = [{ id: "11111111-1111-4111-8111-111111111111", name: "Paints", priceKey: "price", categoryKey: null, categoryChoices: [] }];
    render(<SellSection examples={sellExamples("products", "hardware_paint")} style="products" entries={[]} words={words} base={BASE} actions={actions()} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} targets={targets} />);
    const clean = () => expect(document.body.textContent + [...document.querySelectorAll("input")].map((i) => i.placeholder).join(" ")).not.toMatch(/saree|silk|fabric/i);
    clean();
    fireEvent.click(screen.getByText("Import a sheet"));
    const dialog = (await screen.findByRole("dialog")) as HTMLElement;
    clean();
    fireEvent.click(within(dialog).getByRole("radio", { name: "Your products" }));
    const text = "Name,Price\nWall putty 20 kg,850\nPaint roller,220\n";
    const file = new File([text], "stock.csv", { type: "text/csv" });
    if (typeof file.text !== "function") Object.defineProperty(file, "text", { value: async () => text });
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [file] } });
    const add = await within(dialog).findByRole("button", { name: "Add 2 products" });
    clean();
    fireEvent.click(add);
    expect(await within(dialog).findByText("2 products added.")).toBeInTheDocument();
    clean();
  });
  it("a saree shop: several sarees in one breath go into the catalogue one by one, each with its colours and count; words that come back are a NEW saree", async () => {
    const a = actions();
    section("products", { actions: a, live: true, entries: [] });
    fireEvent.click(screen.getByText("Say it"));
    const dialog = (await screen.findByRole("dialog")) as HTMLElement;
    fireEvent.change(dialog.querySelector("#sell-say") as HTMLTextAreaElement, { target: { value: "Dharmavaram pattu saree 9000 rupees, maroon and gold, 3 in stock. Cotton saree 800 rupees and Gadwal saree 4500 to 5000 rupees." } });
    fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
    expect(await within(dialog).findByText("Are these 2 prices right?")).toBeInTheDocument();
    expect(dialog.querySelector('[data-part="row-note"]')).toHaveTextContent("Maroon, Gold");
    expect(dialog.querySelector('[data-part="left-out"]')).toHaveTextContent("I left out: Gadwal saree 4500 to 5000 rupees");
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Add 2 products" }));
    await waitFor(() => expect(dialog.querySelector("#sell-say")).toHaveValue("Gadwal saree 4500 to 5000 rupees"));
    const saves = vi.mocked(a.save).mock.calls;
    expect(saves.map((c) => c[2])).toMatchObject([{ name: "Dharmavaram pattu saree", price: "9000", colours: ["maroon", "gold"], count: "3", stock: "in_stock" }, { name: "Cotton saree", price: "800", colours: ["multi"], count: "" }]);
    fireEvent.change(dialog.querySelector("#sell-say") as HTMLTextAreaElement, { target: { value: "Gadwal saree 4500 rupees\nSilk saree 7000 rupees" } });
    fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
    fireEvent.click(await within(dialog).findByRole("button", { name: "Yes, all" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Add 2 products" }));
    expect(await within(dialog).findByText("2 products added.")).toBeInTheDocument();
    const ids = vi.mocked(a.save).mock.calls.map((c) => c[3]?.freshId);
    expect(new Set(ids).size).toBe(4);
  });
  describe("a saree shop after Say it (review of 24 Dec)", () => {
    const talk = async (text: string, o: Parameters<typeof section>[1] = {}) => {
      const a = o?.actions ?? actions();
      section("products", { live: true, entries: [], ...o, actions: a });
      fireEvent.click(screen.getByText("Say it"));
      const dialog = (await screen.findByRole("dialog")) as HTMLElement;
      fireEvent.change(dialog.querySelector("#sell-say") as HTMLTextAreaElement, { target: { value: text } });
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      return { a: a as SellActions, dialog };
    };
    const noPhoto = (note: "count" | null = null) => vi.fn(async (_s: SellStyle, _i: string | null, form: SellForm[SellStyle], x?: { freshId?: string }) => {
      const id = x?.freshId ?? "5e110009-0000-4000-8000-000000000001";
      const built = buildEntry("products", id, form, null, true);
      if (!built.ok) throw new Error("form");
      return { ok: true as const, data: { entry: built.entry, photosPath: `/catalogue/${id}/edit`, note } };
    }) as unknown as SellActions["save"];
    const first = { ...(entriesOf("products")[0] as Extract<SellEntry, { style: "products" }>), name: "Cotton Saree", pricePaise: 70_000 };

    it("ONE saree with its colour, saved without a photo: the sheet says that customers do not see it yet", async () => {
      const { dialog } = await talk("Cotton saree 800 rupees, red", { actions: actions({ save: noPhoto() }) });
      fireEvent.click(await within(dialog).findByRole("button", { name: "Yes" }));
      fireEvent.click(dialog.querySelector('[data-action="save-all"]') as HTMLElement);
      expect(await within(dialog).findByText("Customers do not see it in the catalogue yet: it has no photo.")).toBeInTheDocument();
      expect(within(dialog).getByRole("link", { name: "Add photos" }).getAttribute("href")).toMatch(/\/catalogue\/[0-9a-f-]+\/edit$/);
    });
    it("several, and words left out: the box has the words and still says that customers do not see them; a count that was not kept is said", async () => {
      const { dialog } = await talk("Cotton saree 800 rupees, 3 in stock. Silk saree 900 rupees. Gadwal saree 4500 to 5000 rupees", { actions: actions({ save: noPhoto("count") }) });
      expect(await within(dialog).findByText(/^I left out/)).toHaveAttribute("role", "status");
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 2 products" }));
      await waitFor(() => expect(dialog.querySelector("#sell-say")).toHaveValue("Gadwal saree 4500 to 5000 rupees"));
      const saved = dialog.querySelector('[data-part="say-saved"]') as HTMLElement;
      expect(saved).toHaveTextContent("Customers do not see these in the catalogue yet.");
      expect(saved).toHaveTextContent("could not save the count");
      expect(within(saved).getByRole("link", { name: "Add photos" })).toHaveAttribute("href", `${BASE}/catalogue`);
    });
    it("a name that is there already is said before Yes and is not added again unasked; the owner may add a second one", async () => {
      const { a, dialog } = await talk("Cotton saree 800 rupees. Silk saree 900 rupees. Dhoti 300 rupees", { entries: [first] });
      expect(await within(dialog).findByText("Already in your list. It is not added again.")).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 2 products" }));
      await waitFor(() => expect(a.save).toHaveBeenCalledTimes(2));
      expect(vi.mocked(a.save).mock.calls.map((c) => (c[2] as { name: string }).name)).toEqual(["Silk saree", "Dhoti"]);
      cleanup();
      const two = await talk("Cotton saree 800 rupees. Silk saree 900 rupees", { entries: [first] });
      fireEvent.click(await within(two.dialog).findByRole("button", { name: "Add a second one" }));
      fireEvent.click(within(two.dialog).getByRole("button", { name: "Yes, all" }));
      fireEvent.click(within(two.dialog).getByRole("button", { name: "Add 2 products" }));
      await waitFor(() => expect(two.a.save).toHaveBeenCalledTimes(2));
    });
    it("a row that is still without its price and words that were left out: the end of the sheet names them and brings them back", async () => {
      const { dialog } = await talk("Cotton saree 800 rupees. Silk saree 900 rupees. Gadwal saree 4500 to 5000 rupees");
      const price = (await within(dialog).findByDisplayValue("Silk saree")).closest("li")!.querySelector('[data-cell="price"]') as HTMLInputElement;
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
      fireEvent.change(price, { target: { value: "" } });
      fireEvent.click(within(dialog).getByRole("button", { name: /^Add / }));
      const end = await waitFor(() => { const e = dialog.querySelector('[data-part="import-done"]'); expect(e).not.toBeNull(); return e as HTMLElement; });
      expect(end).toHaveTextContent("I left out: Gadwal saree 4500 to 5000 rupees");
      fireEvent.click(within(end).getByRole("button"));
      expect(dialog.querySelector("#sell-say")).toHaveValue("Gadwal saree 4500 to 5000 rupees");
    });
    it("a long catalogue: the names are looked up in all of it, not only in what is on the page; one that cannot be read adds nothing", async () => {
      const knownItems = vi.fn(async () => ({ ok: true as const, data: [{ name: "COTTON saree", pricePaise: 70_000 as number | null }] }));
      const { a, dialog } = await talk("Cotton saree 800 rupees. Silk saree 900 rupees", { actions: actions({ knownItems }) });
      expect(await within(dialog).findByText("Already in your list. It is not added again.")).toBeInTheDocument();
      expect(knownItems).toHaveBeenCalledWith(["Cotton saree", "Silk saree"]);
      // a name typed into a row is looked up before anything is saved
      knownItems.mockResolvedValueOnce({ ok: true as const, data: [{ name: "Dhoti", pricePaise: null }] });
      fireEvent.click(within(dialog).getByRole("button", { name: /^Yes/ }));
      fireEvent.change(within(dialog).getByDisplayValue("Silk saree"), { target: { value: "Dhoti" } });
      fireEvent.click(within(dialog).getByRole("button", { name: /^Add 1 / }));
      expect(await within(dialog).findByText("Dhoti: Already in your list. It is not added again.")).toBeInTheDocument();
      expect(a.save).not.toHaveBeenCalled();
      cleanup();
      const one = await talk("Cotton saree 800 rupees, red", { actions: actions({ knownItems }) });
      expect(await within(one.dialog).findByText("Already in your list. It is not added again.")).toBeInTheDocument();
      cleanup();
      for (const words_ of ["Cotton saree 800 rupees. Silk saree 900 rupees", "Cotton saree 800 rupees, red"]) {
        const down = await talk(words_, { actions: actions({ knownItems: vi.fn(async () => ({ ok: false as const, kind: "invalid" as const, error: "We could not read your list." })) }) });
        expect(await within(down.dialog).findByText("We could not read your list.")).toBeInTheDocument();
        expect(down.dialog.querySelector("#sell-say")).toHaveValue(words_);
        cleanup();
      }
    });
    it("ONE saree whose name is changed in the form to one that is there: said first, saved only when Save is pressed again", async () => {
      const knownItems = vi.fn(async (names: string[]) => ({ ok: true as const, data: names.includes("Dhoti") ? [{ name: "Dhoti", pricePaise: null }] : [] }));
      const { a, dialog } = await talk("Cotton saree 800 rupees, red", { actions: actions({ knownItems }) });
      fireEvent.click(await within(dialog).findByRole("button", { name: "Yes" }));
      fireEvent.click(dialog.querySelector('[data-action="change"]') as HTMLElement);
      fireEvent.change(within(dialog).getByDisplayValue("Cotton saree"), { target: { value: "Dhoti" } });
      const save = () => fireEvent.submit(dialog.querySelector('[data-part="form"]') as HTMLFormElement);
      save();
      expect((await within(dialog).findAllByText("You already have one with this name. Saving adds a second one.")).length).toBeGreaterThan(0);
      expect(a.save).not.toHaveBeenCalled();
      save();
      await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    });
    it("the name is changed to one that is there: said at once", async () => {
      const { dialog } = await talk("Blue saree 800 rupees. Silk saree 900 rupees", { entries: [first] });
      fireEvent.change(await within(dialog).findByDisplayValue("Blue saree"), { target: { value: "cotton saree " } });
      expect(within(dialog).getByText("Already in your list. It is not added again.")).toBeInTheDocument();
    });
    it("ONE saree that is there already: Save waits until the owner asks for a second one", async () => {
      const { a, dialog } = await talk("Cotton saree 800 rupees, red", { entries: [first] });
      expect(await within(dialog).findByText("Already in your list. It is not added again.")).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes" }));
      expect(dialog.querySelector('[data-action="save-all"]')).toBeDisabled();
      fireEvent.click(within(dialog).getByRole("button", { name: "Add a second one" }));
      fireEvent.click(dialog.querySelector('[data-action="save-all"]') as HTMLElement);
      await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
      cleanup();
      const form = await talk("Cotton saree 800 rupees", { entries: [first] });
      expect(await within(form.dialog).findByText("You already have one with this name. Saving adds a second one.")).toBeInTheDocument();
    });
    it("an Admin is told that only the price range is kept", async () => {
      const { dialog } = await talk("Cotton saree 800 rupees. Silk saree 900 rupees", { ownerPrice: false });
      expect(await within(dialog).findByText(/^Only the owner sets the exact price/)).toBeInTheDocument();
    });
  });
  describe("a shop without the catalogue: everything goes into its own lists (23 Dec)", () => {
    const NEW = (id: string) => ({ id, name: "Your products", kind: "products" as const, isMain: true, rowCount: 0, columns: [{ key: "price", label: "Price", type: "rupees" as const, choices: [], role: "price" as const, billingPeriod: "one_time" as const, quoteDefault: true }, { key: "quantity", label: "Quantity", type: "number" as const, choices: [], role: "quantity" as const, billingPeriod: null, quoteDefault: false }] });
    const own = (over: Partial<SellActions> = {}, targets: typeof TARGETS = []) => {
      const a = actions({ createList: vi.fn(async (i: { id: string }) => ({ ok: true as const, data: NEW(i.id) })), commitList: vi.fn(async () => ({ ok: true as const, data: { created: 1, updated: 0 } })), ...over });
      render(<SellSection ownLists style="products" entries={[]} words={words} base={BASE} actions={a} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} targets={targets} />);
      return a;
    };
    const sayIt = async (text: string) => {
      fireEvent.click(screen.getByText("Say it"));
      const dialog = (await screen.findByRole("dialog")) as HTMLElement;
      fireEvent.change(dialog.querySelector("#sell-say") as HTMLTextAreaElement, { target: { value: text } });
      return dialog;
    };
    it("Say it: nothing is made until Add; then the first list is made and the item goes in with its price and count", async () => {
      const a = own();
      expect(document.querySelector('[data-part="list"]')).toBeNull();
      const dialog = await sayIt("Wall putty 20 kg, 850 rupees, 4 in stock");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText("₹850. Is that the price?")).toBeInTheDocument();
      expect(within(dialog).getByText("This is what I understood. Check it, then add it.")).toBeInTheDocument();
      expect(dialog.querySelector('[data-action="import-add"]')).toBeDisabled();
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes" }));
      expect(dialog.querySelector('[data-part="row-status"]')).toHaveTextContent("Ready");
      expect(a.createList).not.toHaveBeenCalled();
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 1 product" }));
      expect(await within(dialog).findByRole("link", { name: "Open Your products" })).toBeInTheDocument();
      const made = (a.createList as ReturnType<typeof vi.fn>).mock.calls[0][0] as { id: string; name: string; kind: string };
      expect(made).toMatchObject({ name: "Your products", kind: "products" });
      expect(a.commitList).toHaveBeenCalledWith(made.id, [{ name: "Wall putty 20 kg", cells: { price: 85_000, quantity: 4 } }]);
      expect(within(dialog).getByRole("link", { name: "Open Your products" })).toHaveAttribute("href", `${BASE}/what-you-sell/lists/${made.id}`);
      expect(a.save).not.toHaveBeenCalled(); // never the catalogue
    });
    it("no money word: asked as the price and out of the name; the question has the focus, and after Yes the heading, never Add", async () => {
      own();
      const dialog = await sayIt("Saree 1500");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText("₹1,500. Is that the price?")).toBeInTheDocument();
      expect(within(dialog).getByDisplayValue("Saree")).toBeInTheDocument();
      await waitFor(() => expect(dialog.querySelector('[data-part="heard-price"]')).toHaveFocus());
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes" }));
      await waitFor(() => expect(dialog.querySelector("#sell-title")).toHaveFocus());
    });
    it("'Honda Activa 125' is a name: with another price one press puts the number back", async () => {
      own();
      const dialog = await sayIt("Honda Activa 125");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText("₹125. Is that the price?")).toBeInTheDocument();
      fireEvent.change(dialog.querySelector('[data-cell="price"]') as HTMLInputElement, { target: { value: "95000" } });
      expect(within(dialog).getByDisplayValue("Honda Activa")).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole("button", { name: "Put 125 back in the name" }));
      expect(within(dialog).getByDisplayValue("Honda Activa 125")).toBeInTheDocument();
      expect(dialog.querySelector('[data-part="row-status"]')).toHaveTextContent("Ready");
    });
    it("more than a list can keep (₹1 crore) is not asked; the row says why", async () => {
      own();
      const dialog = await sayIt("Diamond set 20000000 rupees");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      await waitFor(() => expect(dialog.querySelector('[data-part="row-status"]')).toHaveTextContent("The highest price I can save here is ₹1,00,00,000"));
      expect(within(dialog).queryByText(/Is that the price/)).toBeNull();
    });
    it("paise are asked as they are saved", async () => {
      const a = own();
      const dialog = await sayIt("Screw 2.50 rupees");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText("₹2.50. Is that the price?")).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes" }));
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 1 product" }));
      await waitFor(() => expect(a.commitList).toHaveBeenCalledWith(expect.any(String), [{ name: "Screw", cells: { price: 250 } }]));
    });
    it("what was said and is kept nowhere is named under the row", async () => {
      own();
      const dialog = await sayIt("Soap 50 rupees, shampoo 60");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText("₹50. Is that the price?")).toBeInTheDocument();
      expect(dialog.querySelector('[data-part="row-note"]')).toHaveTextContent("I left out: shampoo 60");
    });
    it("several products in one breath: every one is a row with its price, one Yes for all, and all go into the list in one call", async () => {
      const a = own();
      const dialog = await sayIt("Wall putty 20 kg 850 rupees, 4 in stock. Red paint 1200 rupees and maroon brush 60 rupees, large");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText("Are these 3 prices right?")).toBeInTheDocument();
      expect(within(dialog).getAllByRole("textbox").map((x) => (x as HTMLInputElement).value)).toEqual(["Wall putty 20 kg", "850", "Red paint", "1200", "maroon brush", "60"]);
      expect(dialog.querySelector('[data-action="import-add"]')).toBeDisabled();
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
      expect(a.createList).not.toHaveBeenCalled();
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 3 products" }));
      await waitFor(() => expect(a.commitList).toHaveBeenCalledWith(expect.any(String), [{ name: "Wall putty 20 kg", cells: { price: 85_000, quantity: 4 } }, { name: "Red paint", cells: { price: 120_000 } }, { name: "maroon brush", cells: { price: 6_000 } }]));
    });
    it("a name that is in the list already: the old and the new price are shown before Yes; a list that cannot be read adds nothing", async () => {
      const at = { ...TARGETS[0], priceKey: "price" };
      const knownRows = vi.fn(async () => ({ ok: true as const, data: [] as { name: string; cells: Record<string, number> }[] }));
      knownRows.mockResolvedValueOnce({ ok: true as const, data: [{ name: "wall PUTTY", cells: { price: 70_000 } }, { name: "Brush", cells: {} }] });
      const a = own({ knownRows }, [at]);
      const dialog = await sayIt("Wall putty 850 rupees. Brush 60 rupees. Roller 220 rupees");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText("Already in your list: the price changes from ₹700 to ₹850")).toBeInTheDocument();
      expect(within(dialog).getByText("Already in your list: its price becomes ₹60")).toBeInTheDocument();
      expect(within(dialog).getAllByText(/^Already in your list/)).toHaveLength(2);
      expect(knownRows).toHaveBeenCalledWith(at.id, ["Wall putty", "Brush", "Roller"]);
      // a name typed into the row is looked up before anything is sent
      knownRows.mockResolvedValueOnce({ ok: true as const, data: [{ name: "Paint", cells: { price: 10_000 } }] });
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
      fireEvent.change(within(dialog).getByDisplayValue("Roller"), { target: { value: "Paint" } });
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 3 products" }));
      await waitFor(() => expect(within(dialog).getAllByText(/the price changes from ₹100 to ₹220/).length).toBeGreaterThan(0));
      expect(a.commitList).not.toHaveBeenCalled();
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 3 products" }));
      await waitFor(() => expect(a.commitList).toHaveBeenCalledTimes(1));
      cleanup();
      own({ knownRows: vi.fn(async () => ({ ok: false as const, kind: "invalid" as const, error: "We could not read your list." })) }, [at]);
      const down = await sayIt("Wall putty 850 rupees. Brush 60 rupees");
      fireEvent.submit(down.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(down).findByText("We could not read your list.")).toBeInTheDocument();
      expect(down.querySelector("#sell-say")).toHaveValue("Wall putty 850 rupees. Brush 60 rupees");
    });
    it("a part that is not clear is named, and after Add it is back in the box", async () => {
      const a = own();
      const dialog = await sayIt("Soap 50 rupees, shampoo 60 to 70 rupees, brush 20 rupees");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      await waitFor(() => expect(dialog.querySelector('[data-part="left-out"]')).toHaveTextContent("I left out: shampoo 60 to 70 rupees"));
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes, all" }));
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 2 products" }));
      await waitFor(() => expect(dialog.querySelector("#sell-say")).toHaveValue("shampoo 60 to 70 rupees"));
      expect(dialog.querySelector('[data-part="say-again"]')).toHaveTextContent("Saved. I left out these words.");
      expect(a.commitList).toHaveBeenCalledTimes(1);
    });
    it("two prices of one thing: nothing is read, the box keeps the words and says how to write them", async () => {
      const a = own();
      const said = "Shirt small 100 rupees, large 150 rupees";
      const dialog = await sayIt(said);
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText(`Put each item on its own line, or a comma between them. I left out: ${said}`)).toBeInTheDocument();
      expect(dialog.querySelector("#sell-say")).toHaveValue(said);
      expect(a.createList).not.toHaveBeenCalled();
    });
    it("the owner's own words stand above the row they became", async () => {
      own();
      const dialog = await sayIt("Paint 1200 rupees, no, 1500 not 1200");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      await waitFor(() => expect(dialog.querySelector('[data-part="import-said"]')).toHaveTextContent("Paint 1200 rupees, no, 1500 not 1200"));
      expect(dialog.querySelector('[data-part="row-status"]')).toHaveTextContent("Price?");
      expect(within(dialog).queryByRole("button", { name: "Yes" })).toBeNull(); // nothing to say yes to
      expect(within(dialog).getByRole("button", { name: "No price" })).toBeInTheDocument();
    });
    it("Change empties the price; a typed amount is ready without a question", async () => {
      const a = own();
      const dialog = await sayIt("Paint 450 rupees");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      await within(dialog).findByText("₹450. Is that the price?");
      fireEvent.click(within(dialog).getByRole("button", { name: "Change" }));
      const price = dialog.querySelector('[data-cell="price"]') as HTMLInputElement;
      expect(price).toHaveValue("");
      expect(price).toHaveFocus();
      expect(dialog.querySelector('[data-part="row-status"]')).toHaveTextContent("Price?");
      fireEvent.change(price, { target: { value: "480" } });
      expect(dialog.querySelector('[data-part="row-status"]')).toHaveTextContent("Ready");
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 1 product" }));
      await waitFor(() => expect(a.commitList).toHaveBeenCalledWith(expect.any(String), [{ name: "Paint", cells: { price: 48_000 } }]));
    });
    it("said in Telugu: the name and the price are found; with no price it asks, and 'No price' is the owner's own choice", async () => {
      const a = own();
      let dialog = await sayIt("సిమెంట్ బస్తా 420 రూపాయలు");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByDisplayValue("సిమెంట్ బస్తా")).toBeInTheDocument();
      expect(within(dialog).getByDisplayValue("420")).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole("button", { name: "Yes" }));
      expect(dialog.querySelector('[data-part="row-status"]')).toHaveTextContent("Ready");
      cleanup();
      const b = own();
      dialog = await sayIt("సిమెంట్ బస్తా");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      const status = () => dialog.querySelector('[data-part="row-status"]');
      await waitFor(() => expect(status()).toHaveTextContent("Price?"));
      expect(dialog.querySelector('[data-action="import-add"]')).toBeDisabled();
      fireEvent.click(within(dialog).getByRole("button", { name: "No price" }));
      expect(status()).toHaveTextContent("Ready, no price");
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 1 product" }));
      await waitFor(() => expect(b.commitList).toHaveBeenCalledWith(expect.any(String), [{ name: "సిమెంట్ బస్తా", cells: {} }]));
      expect(a.commitList).not.toHaveBeenCalled();
    });
    it("a count said for a list with no stock column: the row says it is not kept", async () => {
      own({}, [TARGETS[0]]);
      const dialog = await sayIt("Wall putty 20 kg 850 rupees 4 in stock");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      expect(await within(dialog).findByText(/4 in stock: not kept, this list has no place for it/)).toBeInTheDocument();
    });
    it("a file into a shop with no list: nothing is made until Add, and a file that cannot be read leaves no empty list", async () => {
      vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000aa" }), { status: 200, headers: { "content-type": "application/json" } })));
      const a = own({ readProducts: vi.fn(async () => ({ ok: false as const, kind: "invalid" as const, error: "We could not read that." })) as unknown as SellActions["readProducts"] });
      fireEvent.click(screen.getByText("Import a sheet"));
      const dialog = (await screen.findByRole("dialog")) as HTMLElement;
      const drop = (f: File) => fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [f] } });
      drop(new File(["x"], "blurred.jpg", { type: "image/jpeg" }));
      expect(await within(dialog).findByText("We could not read that.")).toBeInTheDocument();
      expect(a.createList).not.toHaveBeenCalled();
      const csv = new File(["Item,Rate,Qty\nPaint roller,12.50,6\nBrush,,"], "list.csv", { type: "text/csv" });
      if (!csv.text) Object.defineProperty(csv, "text", { value: async () => "Item,Rate,Qty\nPaint roller,12.50,6\nBrush,," });
      drop(csv);
      fireEvent.click(await within(dialog).findByRole("button", { name: "Add 2 products" }));
      expect(a.createList).toHaveBeenCalledTimes(1);
      await waitFor(() => expect(a.commitList).toHaveBeenCalledWith(expect.any(String), [{ name: "Paint roller", cells: { price: 1250, quantity: 6 } }, { name: "Brush", cells: {} }]));
      vi.unstubAllGlobals();
    });
    it("a list that cannot be made: the reason in one sentence, the row stays, and the next try sends the SAME id", async () => {
      const a = own({ createList: vi.fn(async () => ({ ok: false as const, error: "unavailable" as const })) });
      const dialog = await sayIt("Paint roller, 220 rupees");
      fireEvent.submit(dialog.querySelector('[data-part="say"]') as HTMLFormElement);
      fireEvent.click(await within(dialog).findByRole("button", { name: "Yes" }));
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 1 product" }));
      expect(await within(dialog).findByText("We could not do that just now. Try again in a minute.")).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole("button", { name: "Add 1 product" }));
      await waitFor(() => expect(a.createList).toHaveBeenCalledTimes(2));
      const ids = (a.createList as ReturnType<typeof vi.fn>).mock.calls.map((c) => (c[0] as { id: string }).id);
      expect(ids[0]).toBe(ids[1]);
      expect(a.commitList).not.toHaveBeenCalled();
    });
    it("a photo goes up and is read into the shop's own list; with one list there is nothing to choose, with two it asks, and the catalogue is never a choice", async () => {
      vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true, file_id: "5e110009-0000-4000-8000-0000000000aa" }), { status: 200, headers: { "content-type": "application/json" } })));
      const previewList = vi.fn(async () => ({ ok: true as const, data: { rows: [{ name: "Gold ring", cells: { retail: 2_500_000 } }], unclear: false } }));
      own({ previewList }, [TARGETS[0]]);
      fireEvent.click(screen.getByText("Photograph a price list"));
      let dialog = (await screen.findByRole("dialog")) as HTMLElement;
      expect(dialog.querySelector('[data-part="import-target"]')).toBeNull();
      fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [new File(["x"], "list.jpg", { type: "image/jpeg" })] } });
      expect(await within(dialog).findByDisplayValue("Gold ring")).toBeInTheDocument();
      expect(previewList).toHaveBeenCalledWith(TARGETS[0].id, "5e110009-0000-4000-8000-0000000000aa");
      vi.unstubAllGlobals();
      cleanup();
      own({}, TARGETS);
      dialog = await sayIt("Paint roller, 220 rupees");
      expect([...dialog.querySelectorAll('[role="radio"]')].map((r) => r.textContent)).toEqual(["Dress materials", "Blouses"]);
      expect(within(dialog).getByText("Choose a list first.")).toBeInTheDocument();
    });
  });
  it("a sheet into the catalogue: a row with no price waits for 'No price', and is then saved with nothing made up", async () => {
    const a = actions();
    render(<SellSection style="products" entries={entriesOf("products")} words={words} base={BASE} actions={a} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} />);
    fireEvent.click(screen.getByText("Import a sheet"));
    const dialog = (await screen.findByRole("dialog")) as HTMLElement;
    const text = "Item,Rate\nPlain saree,";
    const csv = new File([text], "list.csv", { type: "text/csv" });
    Object.defineProperty(csv, "text", { value: async () => text });
    fireEvent.change(dialog.querySelector('[data-part="pick-file"]') as HTMLInputElement, { target: { files: [csv] } });
    expect(await within(dialog).findByText("Price?")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "No price" }));
    fireEvent.click(dialog.querySelector('[data-action="import-add"]') as HTMLElement);
    await waitFor(() => expect(a.save).toHaveBeenCalledWith("products", null, expect.objectContaining({ name: "Plain saree", price: "" }), expect.anything()));
  });
  it("with no list of his own there is nothing to choose: the catalogue as before", async () => {
    render(<SellSection style="products" entries={entriesOf("products")} words={words} base={BASE} actions={actions()} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} />);
    fireEvent.click(screen.getByText("Import a sheet"));
    const dialog = (await screen.findByRole("dialog")) as HTMLElement;
    expect(within(dialog).queryByRole("radiogroup")).toBeNull();
    expect(dialog.querySelector('[data-part="pick-file"]')).not.toBeDisabled();
  });
});


describe("the Say it example follows the business type (10 Dec 2026)", () => {
  it("a digital products seller is told 'Course notes PDF', not a saree; no examples = the style's own", () => {
    const { unmount } = render(<SellSection examples={{ say: "“Course notes PDF, 499 rupees, instant download.”", name: "Course notes PDF" }} style="products" entries={entriesOf("products")} words={words} base={BASE} actions={actions()} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} />);
    expect(document.body.textContent).toContain("Course notes PDF, 499 rupees");
    expect(document.body.textContent).not.toContain("Kanjivaram silk saree, 8,500 rupees");
    unmount();
    render(<SellSection style="products" entries={entriesOf("products")} words={words} base={BASE} actions={actions()} live ownerPrice paths={{ photos: null, sheet: null }} oldLinks={[]} />);
    expect(document.body.textContent).toContain("Kanjivaram silk saree, 8,500 rupees");
  });
});
