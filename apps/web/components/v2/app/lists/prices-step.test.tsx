import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Column, Row, RowPage, SellList } from "@/lib/lists/types";

import { PricesStep } from "./PricesStep";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));
afterEach(cleanup);

const words = appDict("en");
const col = (key: string, label: string, type: Column["type"], extra: Partial<Column> = {}): Column => ({ key, label, type, choices: [], role: null, billingPeriod: null, quoteDefault: false, ...extra });
const TWO = [col("name", "Name", "text"), col("from", "Price", "rupees", { role: "price", billingPeriod: "one_time", quoteDefault: true }), col("up", "Up to (₹)", "rupees", { role: "price", billingPeriod: "one_time" }), col("note", "Note", "text")];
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
    expect(sent.map((c) => c.label)).toEqual(["Name", "Price", "Note", "Up to (₹)"]);
    expect(sent[3].role).toBe("price");
    cleanup();
    draw({ owner: false });
    expect(screen.getByLabelText("Pure handloom sarees: From ₹")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save prices" })).toBeNull();
    expect(screen.getByText("Only the Owner can change prices.")).toBeInTheDocument();
  });
  it("a list with no price column and a list with no items each say so in words", () => {
    draw({ columns: [col("name", "Name", "text")] });
    expect(screen.getByText(/This list has no price yet/)).toBeInTheDocument();
    cleanup();
    draw({ rows: { items: [], nextCursor: null } });
    expect(screen.getByText(/Add the items first/)).toBeInTheDocument();
  });
});
