import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi, type Mock } from "vitest";

import { parsePreview } from "@/lib/api/pricelists";
import { BAD_JSON, ITEM_JSON, PREVIEW_JSON } from "@/lib/api/pricelists-fixtures";

import { appDict } from "@/i18n/app";

import { HELP_ROW, PriceListImport, breaksText } from "./price-list-import";

const GOOD_TEXT = "sku,name,unit_price,moq,tax_bps\nSYN-KJ-RED-01,x,4200,4,500\n";
const props = (over: Partial<Parameters<typeof PriceListImport>[0]> = {}) => ({
  preview: vi.fn(async () => ({ ok: true as const, preview: parsePreview(PREVIEW_JSON) })),
  commit: vi.fn(async () => ({ ok: true as const, message: "Saved: price list version 2 with 2 products, in force from 6 Oct 2026. Nothing was sent to anyone." })),
  today: "2026-10-06",
  secondFactorMissing: false,
  ...over,
});
const type = (text: string) => fireEvent.change(screen.getByLabelText("Or paste the file's text"), { target: { value: text } });
const check = async () => act(async () => fireEvent.click(screen.getByRole("button", { name: "Check the file" })));

describe("PriceListImport", () => {
  it("the example row is any shop's, not a saree shop's, in every language (the reviewed tax words are untouched)", () => {
    for (const l of ["en", "te", "hi", "kn"] as const) expect((appDict(l) as Record<string, string>)["pl.columns_help"], l).toContain(HELP_ROW);
    render(<PriceListImport {...props()} />);
    expect(document.body).toHaveTextContent("ITEM-001,Product A,450,1,500");
    expect(document.body).not.toHaveTextContent(/saree|kanchi/i);
    expect(decodeURIComponent(document.body.innerHTML.replace(/%(?![0-9A-F]{2})/gi, "%25"))).not.toMatch(/saree/i); // the downloadable example too
  });
  it("starts empty, with the date of today, and says a check writes nothing", () => {
    render(<PriceListImport {...props()} />);
    expect((screen.getByLabelText("The price list starts on") as HTMLInputElement).value).toBe("2026-10-06");
    expect(screen.getByText("Checking writes nothing.")).toBeInTheDocument();
    expect(screen.getByLabelText("Choose a CSV file")).toHaveAttribute("type", "file");
    expect(screen.queryByRole("button", { name: /Save as a new price list version/ })).toBeNull();
  });

  it("a check sends the text and the date to the action, then shows the table of what the file would become", async () => {
    const p = props();
    render(<PriceListImport {...p} />);
    type(GOOD_TEXT);
    await check();
    const table = await screen.findByRole("table", { name: "What the file would become" });
    const sent = ((p.preview as unknown as Mock).mock.calls as [unknown, FormData][])[0][1];
    expect(sent.get("csv")).toBe(GOOD_TEXT);
    expect(sent.get("effective_from")).toBe("2026-10-06");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent("SYN-KJ-RED-01");
    expect(rows[1]).toHaveTextContent("₹4,200.00 per piece");
    expect(rows[1]).toHaveTextContent("5%");
    expect(rows[1]).toHaveTextContent("10+ ₹4,000.00; 50+ ₹3,900.00");
    expect(rows[2]).toHaveTextContent("₹2,800.50 per set");
    expect(rows[2]).toHaveTextContent("12.5%");
    expect(rows[2]).toHaveTextContent("(differs)");
    expect(screen.getByRole("heading", { name: "The file is good" })).toBeInTheDocument();
  });

  it("a check on lines the browser sent with CRLF line ends still shows its result (the browser changes a textarea's line ends in a form)", async () => {
    const p = props({ preview: vi.fn(async (_prev: unknown, fd: FormData) => { fd.set("csv", String(fd.get("csv")).replace(/\n/g, "\r\n")); return { ok: true as const, preview: parsePreview(PREVIEW_JSON) }; }) as never });
    render(<PriceListImport {...p} />);
    type(GOOD_TEXT);
    await check();
    expect(await screen.findByRole("heading", { name: "The file is good" })).toBeInTheDocument();
    expect(screen.queryByText(/changed since the last check/)).toBeNull();
  });

  it("an Excel file, a photo or a PDF is not put in the box as garbage: the owner is told where to give it", async () => {
    render(<PriceListImport {...props()} />);
    const input = screen.getByLabelText("Choose a CSV file") as HTMLInputElement;
    await act(async () => fireEvent.change(input, { target: { files: [new File([new Uint8Array([80, 75, 3, 4, 0, 0])], "rates.xlsx")] } }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This file is not a plain list");
    expect((screen.getByLabelText("Or paste the file's text") as HTMLTextAreaElement).value).toBe("");
  });

  it("offers an example file to download", () => {
    render(<PriceListImport {...props()} />);
    expect(screen.getByRole("button", { name: "Download an example file" })).toBeInTheDocument();
  });

  it("a file with problems lists them with their rows and columns and offers no save", async () => {
    render(<PriceListImport {...props({ preview: vi.fn(async () => ({ ok: true as const, preview: parsePreview(BAD_JSON) })) })} />);
    type("x");
    await check();
    const list = await screen.findByRole("list", { name: "Problems in the file" });
    const items = within(list).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Row 1, product code: The product code may use only letters");
    expect(items[1]).toHaveTextContent("Row 3, unit price: This is not an amount in rupees");
    expect(items[2]).toHaveTextContent("The file: The file is too big");
    expect(screen.getByRole("heading", { name: "The file has problems" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Save as a new price list version/ })).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("while a check is running the button says so and cannot be pressed again", async () => {
    let finish: (v: { ok: true; preview: ReturnType<typeof parsePreview> }) => void = () => {};
    const slow = vi.fn(() => new Promise<{ ok: true; preview: ReturnType<typeof parsePreview> }>((resolve) => (finish = resolve)));
    render(<PriceListImport {...props({ preview: slow })} />);
    type(GOOD_TEXT);
    await check();
    expect(screen.getByRole("button", { name: "Checking..." })).toBeDisabled();
    await act(async () => finish({ ok: true, preview: parsePreview(PREVIEW_JSON) }));
    expect(await screen.findByRole("button", { name: "Check the file" })).toBeEnabled();
  });

  it("after a clean check the save button works for exactly that text and date, with the check's version id", async () => {
    const p = props();
    render(<PriceListImport {...p} />);
    type(GOOD_TEXT);
    await check();
    const save = await screen.findByRole("button", { name: "Save as a new price list version" });
    expect(save).toBeEnabled();
    const versionId = (document.querySelector('input[name="version_id"]') as HTMLInputElement).value;
    expect(versionId).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    await act(async () => fireEvent.click(save));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved: price list version 2 with 2 products"));
    const sent = ((p.commit as unknown as Mock).mock.calls as [unknown, FormData][])[0][1];
    expect(sent.get("csv")).toBe(GOOD_TEXT);
    expect(sent.get("effective_from")).toBe("2026-10-06");
    expect(sent.get("version_id")).toBe(versionId);
  });

  it("an edit after the check removes the verdict and switches the save off until the file is checked again, and a new check is a new version", async () => {
    render(<PriceListImport {...props()} />);
    type(GOOD_TEXT);
    await check();
    const first = (document.querySelector('input[name="version_id"]') as HTMLInputElement).value;
    expect(await screen.findByRole("button", { name: "Save as a new price list version" })).toBeEnabled();
    expect(screen.getByRole("heading", { name: "The file is good" })).toBeInTheDocument();
    type(GOOD_TEXT + "SYN-KJ-BLUE-01,y,4200,4,500\n");
    expect(screen.queryByRole("heading", { name: "The file is good" })).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeDisabled();
    expect(screen.getByText(/changed since the check/)).toBeInTheDocument();
    type(GOOD_TEXT); // back to the checked text: the check is still the check of THIS text
    expect(screen.getByRole("heading", { name: "The file is good" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("The price list starts on"), { target: { value: "2026-10-07" } });
    expect(screen.queryByRole("heading", { name: "The file is good" })).toBeNull();
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeDisabled();
    await check();
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeEnabled();
    expect((document.querySelector('input[name="version_id"]') as HTMLInputElement).value).not.toBe(first);
  });

  it("while the very first check runs there is no verdict and Save is shown but disabled", async () => {
    let finish: (v: { ok: true; preview: ReturnType<typeof parsePreview> }) => void = () => {};
    const slow = vi.fn(() => new Promise<{ ok: true; preview: ReturnType<typeof parsePreview> }>((resolve) => (finish = resolve)));
    render(<PriceListImport {...props({ preview: slow })} />);
    type(GOOD_TEXT);
    await check();
    expect(screen.queryByRole("heading", { name: "The file is good" })).toBeNull();
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeDisabled();
    await act(async () => finish({ ok: true, preview: parsePreview(PREVIEW_JSON) }));
    expect(await screen.findByRole("heading", { name: "The file is good" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeEnabled();
  });

  it("while a NEW check runs the old verdict is gone and Save is disabled, even for unchanged text; the new verdict is of the new text", async () => {
    let finish: (v: { ok: true; preview: ReturnType<typeof parsePreview> }) => void = () => {};
    const results = [{ ok: true as const, preview: parsePreview(PREVIEW_JSON) }];
    const preview = vi.fn(() =>
      results.length > 0 ? Promise.resolve(results.shift()!) : new Promise<{ ok: true; preview: ReturnType<typeof parsePreview> }>((resolve) => (finish = resolve)),
    );
    render(<PriceListImport {...props({ preview })} />);
    type(GOOD_TEXT);
    await check();
    expect(await screen.findByRole("button", { name: "Save as a new price list version" })).toBeEnabled();
    await check(); // the second check is slow
    expect(screen.getByRole("button", { name: "Checking..." })).toBeDisabled();
    expect(screen.queryByRole("heading", { name: "The file is good" })).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeDisabled();
    type(GOOD_TEXT + "x"); // edited while it runs
    await act(async () => finish({ ok: true, preview: parsePreview(PREVIEW_JSON) }));
    expect(screen.queryByRole("heading", { name: "The file is good" })).toBeNull(); // the answer is for the old text
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeDisabled();
    type(GOOD_TEXT);
    expect(screen.getByRole("heading", { name: "The file is good" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save as a new price list version" })).toBeEnabled();
  });

  it("without the second factor a clean check offers the notice, not the save", async () => {
    render(<PriceListImport {...props({ secondFactorMissing: true })} />);
    type(GOOD_TEXT);
    await check();
    expect(await screen.findByRole("note")).toHaveTextContent("Saving a price list needs your two-step code, if you turned it on.");
    expect(screen.getByRole("link", { name: "Open the Security page" })).toHaveAttribute("href", "/app/security");
    expect(screen.queryByRole("button", { name: /Save as a new price list version/ })).toBeNull();
  });

  it("shows a failed check or save as a plain sentence", async () => {
    const p = props({ preview: vi.fn(async () => ({ ok: false as const, error: "Paste the file's text or choose a file first." })) });
    render(<PriceListImport {...p} />);
    await check();
    expect(await screen.findByRole("alert")).toHaveTextContent("Paste the file's text or choose a file first.");
    const q = props({ commit: vi.fn(async () => ({ ok: false as const, error: "This needs your two-step code, if you turned it on." })) });
    document.body.innerHTML = "";
    render(<PriceListImport {...q} />);
    type(GOOD_TEXT);
    await check();
    await act(async () => fireEvent.click(await screen.findByRole("button", { name: "Save as a new price list version" })));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("This needs your two-step code, if you turned it on."));
  });

  it("a pasted text over 900,000 bytes (Telugu counts three bytes a character) is stopped in the browser: the action is never called", async () => {
    const p = props();
    render(<PriceListImport {...p} />);
    type("\u0c05".repeat(300_001));
    await check();
    expect(await screen.findByRole("alert")).toHaveTextContent("The file is too big: at most 900,000 bytes (about 900 KB).");
    expect(p.preview).not.toHaveBeenCalled();
    type("\u0c05".repeat(300_000));
    await check();
    await waitFor(() => expect(p.preview).toHaveBeenCalledTimes(1));
    expect(screen.queryByText(/too big/)).toBeNull();
  });

  it("puts a chosen file's text in the box, and refuses one over 2 MB", async () => {
    render(<PriceListImport {...props()} />);
    const input = screen.getByLabelText("Choose a CSV file") as HTMLInputElement;
    const file = new File([GOOD_TEXT], "prices.csv", { type: "text/csv" });
    await act(async () => fireEvent.change(input, { target: { files: [file] } }));
    await waitFor(() => expect((screen.getByLabelText("Or paste the file's text") as HTMLTextAreaElement).value).toBe(GOOD_TEXT));
    const big = new File(["x"], "big.csv");
    Object.defineProperty(big, "size", { value: 900_001 });
    await act(async () => fireEvent.change(input, { target: { files: [big] } }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The file is too big: at most 900,000 bytes (about 900 KB).");
    const exact = new File(["y,z"], "exact.csv");
    Object.defineProperty(exact, "size", { value: 900_000 });
    await act(async () => fireEvent.change(input, { target: { files: [exact] } }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    expect((screen.getByLabelText("Or paste the file's text") as HTMLTextAreaElement).value).toBe("y,z");
  });

  it("renders a hostile name or sku as text, never as markup", async () => {
    const hostile = parsePreview({ ...PREVIEW_JSON, items: [{ ...ITEM_JSON, sku: "A-1", name: "<img src=x onerror=alert(1)> Boss", catalog_name: "<b>bold</b>" }] });
    render(<PriceListImport {...props({ preview: vi.fn(async () => ({ ok: true as const, preview: hostile })) })} />);
    type("x");
    await check();
    await screen.findByRole("table");
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("table b")).toBeNull();
    expect(screen.getByText(/<img src=x onerror=alert\(1\)> Boss/)).toBeInTheDocument();
  });
});

describe("breaksText", () => {
  it("is 'none' without breaks and a list of quantity and price with them", () => {
    expect(breaksText(parsePreview(PREVIEW_JSON).items[1])).toBe("none");
    expect(breaksText(parsePreview(PREVIEW_JSON).items[0])).toBe("10+ ₹4,000.00; 50+ ₹3,900.00");
  });
});

describe("rows of the file that were not used because the price comes from the item (C1 998870, kept_from_items)", () => {
  const kept = [
    { name: "Teak bed", sku: "ITEM-1", file_price_paise: 3000000, kept_price_paise: 3850000 },
    { name: "Sofa", sku: "ITEM-2", file_price_paise: 2000000, kept_price_paise: null },
  ];
  it("says 'These prices come from What you sell. Change them there.' and names each row: the file's price and the price kept", async () => {
    const p = props({ preview: vi.fn(async () => ({ ok: true as const, preview: parsePreview({ ...PREVIEW_JSON, kept_from_items: kept }) })) });
    render(<PriceListImport {...p} />);
    type(GOOD_TEXT);
    await check();
    const box = document.querySelector('[data-part="kept-from-items"]') as HTMLElement;
    expect(box).not.toBeNull();
    expect(box).toHaveTextContent("These prices come from What you sell. Change them there.");
    expect(box).toHaveTextContent("Teak bed: the file says ₹30,000.00, the price kept is ₹38,500.00.");
    expect(box).toHaveTextContent("Sofa: the file says ₹20,000.00. This item cannot be quoted now.");
  });
  it("an API without the key shows nothing of it", async () => {
    render(<PriceListImport {...props()} />);
    type(GOOD_TEXT);
    await check();
    expect(document.querySelector('[data-part="kept-from-items"]')).toBeNull();
  });
  it("reads the key strictly: a row without a price is a contract error, an absent key is an empty list", () => {
    expect(parsePreview(PREVIEW_JSON).kept_from_items).toEqual([]);
    expect(() => parsePreview({ ...PREVIEW_JSON, kept_from_items: [{ name: "x", sku: "y" }] })).toThrow();
  });
});

