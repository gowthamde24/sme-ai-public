import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Column, Row, RowPage, SellList } from "@/lib/lists/types";

import { cellText } from "./ListView";
import { PricesStep } from "./PricesStep";
import { makeT } from "../words";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));
afterEach(cleanup);

const words = appDict("en");
const col = (key: string, label: string, type: Column["type"], extra: Partial<Column> = {}): Column => ({ key, label, type, choices: [], role: null, billingPeriod: null, quoteDefault: false, ...extra });
const TWO = [col("from", "Price", "rupees", { role: "price", billingPeriod: "one_time", quoteDefault: true }), col("up", "Up to (₹)", "rupees", { role: "price", billingPeriod: "one_time" }), col("note", "Note", "text")];
const list = (columns: Column[]): SellList => ({ id: "11111111-1111-4111-8111-111111111111", name: "Sarees", kind: "products", isMain: true, rowCount: 2, columns });
const ROWS: Row[] = [
  { id: "r1", name: "Pure silk self design sarees", cells: { from: 500000, up: 1500000, note: "x" }, active: true },
  { id: "r2", name: "Pure handloom sarees", cells: { from: null, up: null }, active: true },
];
const page: RowPage = { items: ROWS, nextCursor: null };
const acts = () => ({
  load: vi.fn(async () => ({ ok: true as const, data: { items: [], nextCursor: null } })),
  save: vi.fn(async (id: string, input: { name: string; cells: Record<string, unknown>; active: boolean }) => ({ ok: true as const, data: { id, name: input.name, cells: {}, active: true } })),
  saveColumns: vi.fn(async () => ({ ok: true as const, data: list(TWO) })),
});
const draw = (over: { columns?: Column[]; owner?: boolean; rows?: RowPage; a?: ReturnType<typeof acts> } = {}) => {
  const a = over.a ?? acts();
  render(<PricesStep list={list(over.columns ?? TWO)} initial={over.rows ?? page} owner={over.owner ?? true} words={words} base="/b" actions={a as never} />);
  return a;
};

describe("Prices: From ₹ up to ₹ for each item", () => {
  it("each item has its two boxes, filled with whole rupees where a price is set", () => {
    draw();
    expect(screen.getByLabelText("Pure silk self design sarees: From ₹")).toHaveValue("5000");
    expect(screen.getByLabelText("Pure silk self design sarees: up to ₹")).toHaveValue("15000");
    expect(screen.getByLabelText("Pure handloom sarees: From ₹")).toHaveValue("");
  });
  it("Save sends only the rows that changed, keeps the other cells, and lists the rupee columns so the numbers go as rupees", async () => {
    const a = draw();
    fireEvent.change(screen.getByLabelText("Pure handloom sarees: From ₹"), { target: { value: "1,200" } });
    fireEvent.change(screen.getByLabelText("Pure handloom sarees: up to ₹"), { target: { value: "9000" } });
    fireEvent.click(screen.getByRole("button", { name: "Save prices" }));
    await waitFor(() => expect(a.save).toHaveBeenCalledTimes(1));
    expect(a.save).toHaveBeenCalledWith("r2", { name: "Pure handloom sarees", cells: { from: "1,200", up: "9000" }, active: true }, ["from", "up"]);
    expect(await screen.findByRole("status")).toHaveTextContent("Saved 1.");
  });
  it("a price that is not a number, or a top below the start, is said in words with the row and nothing is sent", async () => {
    const a = draw();
    fireEvent.change(screen.getByLabelText("Pure handloom sarees: From ₹"), { target: { value: "lots" } });
    fireEvent.change(screen.getByLabelText("Pure silk self design sarees: up to ₹"), { target: { value: "100" } });
    fireEvent.click(screen.getByRole("button", { name: "Save prices" }));
    expect(await screen.findByText(/Check the boxes marked/)).toBeInTheDocument();
    expect(screen.getByText("Type a number.")).toBeInTheDocument();
    expect(screen.getByText("The top price is lower than the lowest.")).toBeInTheDocument();
    expect(a.save).not.toHaveBeenCalled();
  });
  it("a list with one price offers to add the 'up to' box (the same columns plus one); only the Owner can change anything", async () => {
    const a = draw({ columns: TWO.filter((c) => c.key !== "up") });
    expect(screen.queryByLabelText(/up to ₹/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Add the .up to. price/ }));
    await waitFor(() => expect(a.saveColumns).toHaveBeenCalledTimes(1));
    const sent = (a.saveColumns.mock.calls[0] as unknown[])[0] as { label: string; role?: string | null }[];
    expect(sent.map((c) => c.label)).toEqual(["Price", "Note", "Up to (₹)"]);
    expect(sent[2].role).toBe("price");
    cleanup();
    draw({ owner: false });
    expect(screen.getByLabelText("Pure handloom sarees: From ₹")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save prices" })).toBeNull();
    expect(screen.getByText("Only the Owner can change prices.")).toBeInTheDocument();
  });
  it("adding the 'up to' box stores a range (C1 #1688): the first price becomes 'from' and is no longer the usual price, the new one is 'up_to'", async () => {
    const a = draw({ columns: TWO.filter((c) => c.key !== "up") });
    fireEvent.click(screen.getByRole("button", { name: /Add the .up to. price/ }));
    await waitFor(() => expect(a.saveColumns).toHaveBeenCalledTimes(1));
    const sent = (a.saveColumns.mock.calls[0] as unknown[])[0] as { key?: string; label: string; billingPeriod?: string | null; quoteDefault?: boolean }[];
    expect(sent.find((c) => c.key === "from")).toMatchObject({ billingPeriod: "from", quoteDefault: false });
    expect(sent.find((c) => c.label === "Up to (₹)")).toMatchObject({ billingPeriod: "up_to", quoteDefault: false });
    expect(sent.find((c) => c.key === "note")).toMatchObject({ label: "Note" }); // the other columns as they were
  });
  it("a list made before, with two plain price columns (the first the usual price), offers one press to make them a range; a stored range offers nothing", async () => {
    const a = draw();
    expect(screen.getByText(/may read the first price as the usual price/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Make these two a/ }));
    await waitFor(() => expect(a.saveColumns).toHaveBeenCalledTimes(1));
    const sent = (a.saveColumns.mock.calls[0] as unknown[])[0] as { key?: string; billingPeriod?: string | null; quoteDefault?: boolean }[];
    expect(sent.find((c) => c.key === "from")).toMatchObject({ billingPeriod: "from", quoteDefault: false });
    expect(sent.find((c) => c.key === "up")).toMatchObject({ billingPeriod: "up_to", quoteDefault: false });
    expect(sent).toHaveLength(3); // no column added
    cleanup();
    const RANGE = [col("lo", "From (₹)", "rupees", { role: "price", billingPeriod: "from" }), col("hi", "Up to (₹)", "rupees", { role: "price", billingPeriod: "up_to" })];
    draw({ columns: [...RANGE].reverse(), rows: { items: [{ id: "r1", name: "Pure silk", cells: { lo: 500000, hi: 1500000 }, active: true }], nextCursor: null } });
    expect(screen.queryByRole("button", { name: /Make these two a/ })).toBeNull();
    expect(screen.getByLabelText("Pure silk: From ₹")).toHaveValue("5000"); // found by its period, not by its place
    expect(screen.getByLabelText("Pure silk: up to ₹")).toHaveValue("15000");
  });
  it("both range buttons say how items without a second price will be said; no range is offered for more than two price columns or for a per-month/per-hour price (it would be overwritten)", () => {
    draw();
    expect(screen.getByText('Items without a second price will be said as "from ₹X".')).toBeInTheDocument();
    cleanup();
    draw({ columns: TWO.filter((c) => c.key !== "up") });
    expect(screen.getByText('Items without a second price will be said as "from ₹X".')).toBeInTheDocument();
    cleanup();
    const THREE = [...TWO.slice(0, 2), col("bulk", "Bulk", "rupees", { role: "price", billingPeriod: "one_time" })];
    draw({ columns: THREE });
    expect(screen.queryByRole("button", { name: /Make these two a/ })).toBeNull();
    cleanup();
    draw({ columns: [col("rent", "Rent", "rupees", { role: "price", billingPeriod: "per_month", quoteDefault: true }), col("dep", "Deposit", "rupees", { role: "price", billingPeriod: "one_time" })] });
    expect(screen.queryByRole("button", { name: /Make these two a/ })).toBeNull();
    cleanup();
    draw({ columns: [col("fee", "Fee", "rupees", { role: "price", billingPeriod: "per_hour", quoteDefault: true })] });
    expect(screen.queryByRole("button", { name: /Add the .up to. price/ })).toBeNull();
  });
  it("a list with no price column and a list with no items each say so in words", () => {
    draw({ columns: [col("note", "Note", "text")] });
    expect(screen.getByText(/This list has no price yet/)).toBeInTheDocument();
    cleanup();
    draw({ rows: { items: [], nextCursor: null } });
    expect(screen.getByText(/Add the items first/)).toBeInTheDocument();
  });
});

describe("a stored range is known by its periods alone, and the press says it worked (planner, 29 Dec 2026)", () => {
  // the server's real answer after the press: sell_list_columns_put always keeps ONE default price column, here the "from" one
  const SAVED = [col("from", "Price", "rupees", { role: "price", billingPeriod: "from", quoteDefault: true }), col("up", "Up to (₹)", "rupees", { role: "price", billingPeriod: "up_to" }), col("note", "Note", "text")];
  it("from + up_to with the default on the from column is a stored range: no warning, no button", () => {
    draw({ columns: SAVED });
    expect(screen.queryByText(/may read the first price as the usual price/)).toBeNull();
    expect(screen.queryByRole("button", { name: /Make these two a/ })).toBeNull();
    expect(screen.getByLabelText("Pure silk self design sarees: up to ₹")).toHaveValue("15000");
  });
  it("after the press the shop is told it worked, in a status line", async () => {
    const a = draw();
    a.saveColumns.mockResolvedValueOnce({ ok: true as const, data: list(SAVED) });
    fireEvent.click(screen.getByRole("button", { name: /Make these two a/ }));
    await waitFor(() => expect(a.saveColumns).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("status")).toHaveTextContent(/Saved\. Calls will now say/);
    expect(refresh).toHaveBeenCalled();
  });
  it("a refused press says so and shows no saved line", async () => {
    const a = draw();
    a.saveColumns.mockResolvedValueOnce({ ok: false as const, error: "unavailable" as never } as never);
    fireEvent.click(screen.getByRole("button", { name: /Make these two a/ }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText(/Saved\. Calls will now say/)).toBeNull();
  });
  it("the table cell puts the word where the language does: 'up to ₹1,00,000' in English, the number first in Telugu, Hindi and Kannada", () => {
    const c = col("hi", "Up to", "rupees", { role: "price", billingPeriod: "up_to" });
    const f = col("lo", "From", "rupees", { role: "price", billingPeriod: "from" });
    const en = makeT(appDict("en"));
    expect(cellText(c, 10000000, en)).toBe("up to ₹1,00,000");
    expect(cellText(f, 500000, en)).toBe("from ₹5,000");
    expect(cellText(c, 10000000, makeT(appDict("te")))).toBe("₹1,00,000 వరకు");
    expect(cellText(c, 10000000, makeT(appDict("hi")))).toBe("₹1,00,000 तक");
    expect(cellText(c, 10000000, makeT(appDict("kn")))).toBe("₹1,00,000 ವರೆಗೆ");
    expect(cellText(f, 500000, makeT(appDict("te")))).toBe("₹5,000 నుంచి");
    expect(cellText(f, 500000, makeT(appDict("hi")))).toBe("₹5,000 से शुरू");
    expect(cellText(f, 500000, makeT(appDict("kn")))).toBe("₹5,000 ರಿಂದ");
  });
});

