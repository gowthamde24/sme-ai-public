import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }) }));

import { appDict } from "@/i18n/app";
import type { Column, ColumnTell, SellList } from "@/lib/lists/types";

import { ColumnsEditor } from "./ColumnsEditor";

/** May the phone assistant tell a column to customers (25 Dec 2026): one switch per column with what happens now, a short reason when off; absent = no switch; locked = off and disabled. */
const words = appDict("en");
const tell = (x: Partial<ColumnTell>): ColumnTell => ({ choice: null, tells: false, reason: null, locked: false, ...x });
const col = (key: string, label: string, type: Column["type"], extra: Partial<Column> = {}): Column => ({ key, label, type, choices: [], role: null, billingPeriod: null, quoteDefault: false, ...extra });
const LIST: SellList = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "Flats",
  kind: "products",
  isMain: false,
  rowCount: 3,
  columns: [
    col("bhk", "BHK", "number", { tell: tell({ tells: true }) }),
    col("notes", "Notes", "text", { tell: tell({ reason: "free_text" }) }),
    col("owner_phone", "Owner phone", "text", { tell: tell({ reason: "looks_private" }) }),
    col("photo", "Photo", "text", { tell: tell({ reason: "never", locked: true }) }),
    col("price", "Price", "rupees", { role: "price", billingPeriod: "one_time", quoteDefault: true }),
  ],
};
const row = (key: string) => document.querySelector(`[data-column="${key}"]`) as HTMLElement;
const sw = (key: string) => within(row(key)).getByRole("switch", { name: "Your assistant may tell this to customers" }) as HTMLInputElement;
afterEach(() => {
  cleanup();
  push.mockClear();
});

describe("Edit columns: Your assistant may tell this to customers", () => {
  it("shows what happens now, with the reason when off; a column the call reads anyway (no assistant_tell) has no switch", () => {
    render(<ColumnsEditor list={LIST} words={words} back="/b" save={vi.fn() as never} />);
    expect(sw("bhk")).toBeChecked();
    expect(sw("notes")).not.toBeChecked();
    expect(row("notes")).toHaveTextContent("Free text: switch on if customers may hear it.");
    expect(row("owner_phone")).toHaveTextContent("Looks private.");
    expect(sw("photo")).toBeDisabled();
    expect(row("photo")).toHaveTextContent("Never told: photos, links, quantities and costs stay with you.");
    expect(within(row("price")).queryByRole("switch")).toBeNull();
  });
  it("only a switch the owner touched is sent; untouched ones are absent (the stored value is kept)", async () => {
    const save = vi.fn(async () => ({ ok: true as const, data: LIST }));
    render(<ColumnsEditor list={LIST} words={words} back="/b" save={save} />);
    fireEvent.click(sw("notes"));
    fireEvent.click(screen.getByRole("button", { name: "Save columns" }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    const sent = (save.mock.calls[0] as unknown as [{ key: string; assistantMayTell?: boolean }[]])[0];
    expect(sent.find((c) => c.key === "notes")).toMatchObject({ assistantMayTell: true });
    for (const k of ["bhk", "owner_phone", "photo", "price"]) expect(sent.find((c) => c.key === k)).not.toHaveProperty("assistantMayTell");
  });
  it("a column that looks private asks 'Customers will hear this.' before it goes on; Cancel keeps it off", () => {
    render(<ColumnsEditor list={LIST} words={words} back="/b" save={vi.fn() as never} />);
    fireEvent.click(sw("owner_phone"));
    expect(sw("owner_phone")).not.toBeChecked();
    expect(row("owner_phone")).toHaveTextContent("Customers will hear this.");
    fireEvent.click(within(row("owner_phone")).getByRole("button", { name: "Cancel" }));
    expect(sw("owner_phone")).not.toBeChecked();
    fireEvent.click(sw("owner_phone"));
    fireEvent.click(within(row("owner_phone")).getByRole("button", { name: "Yes, switch on" }));
    expect(sw("owner_phone")).toBeChecked();
  });
  it("a list about people: off and disabled with its reason", () => {
    const people: SellList = { ...LIST, columns: [col("marks", "Marks", "number", { tell: tell({ reason: "people", locked: true }) })] };
    render(<ColumnsEditor list={people} words={words} back="/b" save={vi.fn() as never} />);
    expect(sw("marks")).toBeDisabled();
    expect(row("marks")).toHaveTextContent("This list is about people: never told.");
  });
});

describe("review: after a save, and person lists", () => {
  it("d) a save whose answer makes the list one about people keeps the page and says it at the top; e) the help line", async () => {
    const after: SellList = { ...LIST, columns: [...LIST.columns.map((c) => (c.tell ? { ...c, tell: tell({ reason: "people", locked: true }) } : c)), col("student", "Student name", "text", { tell: tell({ reason: "people", locked: true }) })] };
    const save = vi.fn(async () => ({ ok: true as const, data: after }));
    render(<ColumnsEditor list={LIST} words={words} back="/b" save={save} />);
    expect(screen.getByText("Phone numbers and e-mail addresses are never told.")).toBeInTheDocument();
    expect(document.querySelector('[data-part="tell-people"]')).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Save columns" }));
    expect(await screen.findByText("This list looks like it is about people, so your assistant does not use it on calls.")).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
    expect(sw("bhk")).toBeDisabled();
  });
  it("a) an API that sends no assistant_tell never gets assistant_may_tell (no switch, nothing sent)", async () => {
    const old: SellList = { ...LIST, columns: LIST.columns.map(({ tell: _t, ...c }) => c) };
    const save = vi.fn(async () => ({ ok: true as const, data: old }));
    render(<ColumnsEditor list={old} words={words} back="/b" save={save} />);
    expect(screen.queryByRole("switch")).toBeNull();
    expect(screen.queryByText("Phone numbers and e-mail addresses are never told.")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Save columns" }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    for (const c of (save.mock.calls[0] as unknown as [Record<string, unknown>[]])[0]) expect(c).not.toHaveProperty("assistantMayTell");
  });
});

describe("review: #1788 additions from the API builder", () => {
  it("a number column named like a price (never) says it belongs in a price column", () => {
    const l: SellList = { ...LIST, columns: [col("rate", "Rate", "number", { tell: tell({ reason: "never", locked: true }) })] };
    render(<ColumnsEditor list={l} words={words} back="/b" save={vi.fn() as never} />);
    expect(row("rate")).toHaveTextContent("This looks like a price: make it a price column");
  });
  it("a renamed column with a stored yes sends its yes again; an untouched, unrenamed one sends nothing", async () => {
    const l: SellList = { ...LIST, columns: [col("notes", "Notes", "text", { tell: tell({ choice: true, tells: true, reason: null }) }), col("bhk", "BHK", "number", { tell: tell({ choice: true, tells: true }) })] };
    const save = vi.fn(async () => ({ ok: true as const, data: l }));
    render(<ColumnsEditor list={l} words={words} back="/b" save={save} />);
    fireEvent.change(within(row("notes")).getByLabelText("Column name"), { target: { value: "Owner notes" } });
    fireEvent.click(screen.getByRole("button", { name: "Save columns" }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    const sent = (save.mock.calls[0] as unknown as [{ key: string; assistantMayTell?: boolean }[]])[0];
    expect(sent.find((c) => c.key === "notes")).toMatchObject({ assistantMayTell: true });
    expect(sent.find((c) => c.key === "bhk")).not.toHaveProperty("assistantMayTell");
  });
});
