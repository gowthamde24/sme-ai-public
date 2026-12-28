import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh }) }));

import type { Categories } from "@/lib/api/categories";
import type { ItemSummary } from "@/lib/api/catalogue";

import { CategoryBar, type Chip } from "./CategoryBar";
import { CategoryField, type CategoryChoice } from "./CategoryField";
import { hrefFor, parseQuery } from "./catalogue-logic";
import { ManageButton } from "./ManageButton";
import type { CategoryActions } from "./ManageCategories";
import { SelectShell } from "./SelectMode";
import type { PutActions } from "./SelectLive";

afterEach(() => {
  cleanup();
  nav.refresh.mockClear();
});
const U = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const words = new Proxy({} as Record<string, string>, { get: (_t, k: string) => k });
const data: Categories = { items: [{ id: U(1), name: "Kanchipuram pattu", order: 0, products: 8, entries: 0, listItems: 0 }, { id: U(2), name: "Uppada", order: 1, products: 3, entries: 0, listItems: 0 }], without: { products: 5, entries: 0 }, limit: 60 };
const chips: Chip[] = [{ key: "all", label: "All", n: 16, href: "/c", on: true }, { key: U(1), label: "Kanchipuram pattu", n: 8, href: `/c?category=${U(1)}`, on: false }, { key: U(2), label: "Uppada", n: 3, href: `/c?category=${U(2)}`, on: false }, { key: "none", label: "Without a category", n: 5, href: "/c?category=none", on: false }];
const ok = <T,>(d: T) => ({ ok: true as const, data: d });
const acts = (over: Partial<CategoryActions> = {}): CategoryActions => ({ add: vi.fn(async (id: string, name: string) => ok({ id, name, order: 9, products: 0, entries: 0, listItems: 0 })), rename: vi.fn(async (id: string, name: string) => ok({ id, name, order: 0, products: 8, entries: 0, listItems: 0 })), order: vi.fn(async (ids: string[]) => ok({ ...data, items: ids.map((id) => data.items.find((c) => c.id === id)!) })), remove: vi.fn(async () => ok({ products: 8, entries: 0 })), ...over });

describe("the category address", () => {
  it("keeps one category, or none, in the address with the other filters, and drops anything else", () => {
    expect(parseQuery({ category: U(1), q: "red" })).toMatchObject({ category: U(1), q: "red" });
    expect(parseQuery({ category: "none" }).category).toBe("none");
    expect(parseQuery({ category: "all' or 1=1" }).category).toBeUndefined();
    expect(hrefFor("/b", parseQuery({ category: U(1), q: "red" }))).toBe(`/b/catalogue?q=red&category=${U(1)}`);
  });
});

describe("the category chips (server drawn: links, no script)", () => {
  it("draw All, each category with its count and Without a category; the open one is current", () => {
    render(<CategoryBar words={words} chips={chips} categories={data} actions={null} />);
    expect(screen.getByRole("link", { name: /All/ })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("link", { name: /Kanchipuram pattu/ })).toHaveAttribute("href", `/c?category=${U(1)}`);
    expect(screen.getByRole("link", { name: /Without a category/ })).toHaveTextContent("5");
    expect(screen.queryByRole("button")).toBeNull(); // not Owner or Admin: no edit button
  });
  it("many categories: the first eight on a computer, the rest under More", () => {
    const many: Chip[] = [chips[0], ...Array.from({ length: 12 }, (_, i) => ({ key: `k${i}`, label: `Cat ${i}`, n: 1, href: `/c?category=${i}`, on: false }))];
    render(<CategoryBar words={words} chips={many} categories={data} actions={null} />);
    expect(document.querySelector("details summary")).toHaveTextContent("catalogue.cat.more");
    expect(document.querySelectorAll("details a")).toHaveLength(4);
  });
});

describe("Edit categories (its window loads on the first press)", () => {
  const show = (a: CategoryActions, load?: () => Promise<unknown>) => render(<ManageButton label="Edit" loading="Loading" failed="Failed" words={words} categories={data} actions={a} load={load as never} />);
  it("says Loading, then opens: renames, orders and deletes in one small window", async () => {
    const a = acts();
    show(a);
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    expect(screen.getByRole("button", { name: "Loading" })).toBeDisabled();
    const win = within(await screen.findByRole("dialog"));
    fireEvent.click(win.getAllByRole("button", { name: "catalogue.cat.rename" })[0]);
    fireEvent.change(win.getByLabelText("catalogue.cat.name"), { target: { value: "Kanchi" } });
    fireEvent.click(win.getByRole("button", { name: "catalogue.cat.save" }));
    await waitFor(() => expect(a.rename).toHaveBeenCalledWith(U(1), "Kanchi"));
    fireEvent.click(win.getAllByRole("button", { name: "catalogue.cat.down" })[0]);
    await waitFor(() => expect(a.order).toHaveBeenCalled());
    fireEvent.click(win.getAllByRole("button", { name: "catalogue.cat.delete" })[0]);
    expect(win.getByRole("alert")).toHaveTextContent("catalogue.cat.delete.ask");
    fireEvent.click(win.getByRole("button", { name: "catalogue.cat.delete.yes" }));
    await waitFor(() => expect(a.remove).toHaveBeenCalledTimes(1));
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("a name that is taken says so; a second press of Add after it reuses the same id", async () => {
    const add = vi.fn().mockResolvedValueOnce({ ok: false, error: "name_taken" }).mockResolvedValueOnce(ok({ id: U(9), name: "Uppada", order: 9, products: 0, entries: 0, listItems: 0 }));
    show(acts({ add }));
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    const win = within(await screen.findByRole("dialog"));
    fireEvent.change(win.getByLabelText("catalogue.cat.new"), { target: { value: "Uppada" } });
    fireEvent.click(win.getByRole("button", { name: "catalogue.cat.add" }));
    expect(await win.findByRole("alert")).toHaveTextContent("catalogue.cat.err.name_taken");
    fireEvent.click(win.getByRole("button", { name: "catalogue.cat.add" }));
    await waitFor(() => expect(add).toHaveBeenCalledTimes(2));
    expect(add.mock.calls[1][0]).toBe(add.mock.calls[0][0]);
  });
  it("a window that cannot be loaded says so and the same press tries again", async () => {
    let n = 0;
    const load = vi.fn(async () => {
      if (++n === 1) throw new Error("offline");
      return import("./ManageCategories");
    });
    show(acts(), load);
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Failed");
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });
});

describe("Put in a category (in Select)", () => {
  const item = (n: number) => ({ id: U(100 + n), name: `Item ${n}`, price_paise: null, price_text: null, cover: { id: U(200 + n), thumb_url: null } }) as unknown as ItemSummary;
  const pickable = (i: ItemSummary) => ({ id: i.id, name: i.name, coverId: i.cover?.id ?? null, thumb: null, price: null });
  const many = { search: vi.fn(), send: vi.fn(), openChats: vi.fn(async () => ({ ok: true as const, ids: [] })), windowOf: vi.fn() } as never;
  const page = (put: PutActions) => {
    const list = [1, 2].map(item);
    return (
      <SelectShell words={words} labels={["Select", "Loading", "Failed"]} actions={many} items={list.map(pickable)} outboxHref="/o" put={put}>
        <ul>{list.map((i) => <li key={i.id} data-item-row={i.id} className="relative">{i.name}</li>)}</ul>
      </SelectShell>
    );
  };
  const tickAll = async () => {
    fireEvent.click(screen.getByRole("button", { name: "Select" }));
    await screen.findByText("catalogue.sel.help");
    for (const b of screen.getAllByRole("checkbox")) fireEvent.click(b);
    fireEvent.click(screen.getByRole("button", { name: "catalogue.cat.put" }));
  };
  it("puts the ticked items in a chosen category", async () => {
    const assign = vi.fn(async (to: unknown) => ({ ok: true as const, data: { category: to ? { id: U(1), name: "Kanchipuram pattu" } : null, changed: 2 } }));
    render(page({ categories: [{ id: U(1), name: "Kanchipuram pattu" }], assign }));
    await tickAll();
    fireEvent.click(screen.getByRole("button", { name: "Kanchipuram pattu" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith({ id: U(1) }, [U(101), U(102)]));
    expect(await screen.findByText("catalogue.cat.put.done")).toBeInTheDocument();
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("makes a typed new category, takes items out of theirs, and says a refusal in words", async () => {
    const assign = vi.fn(async () => ({ ok: false as const, error: "A sentence" }));
    render(page({ categories: [], assign }));
    await tickAll();
    fireEvent.change(screen.getByPlaceholderText("catalogue.cat.new"), { target: { value: "Uppada" } });
    fireEvent.click(screen.getByRole("button", { name: "catalogue.cat.save" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith({ name: "Uppada" }, [U(101), U(102)]));
    expect(await screen.findByRole("alert")).toHaveTextContent("A sentence");
    fireEvent.click(screen.getByRole("button", { name: "catalogue.cat.put.remove" }));
    await waitFor(() => expect(assign).toHaveBeenLastCalledWith(null, [U(101), U(102)]));
  });
});

describe("the Category field of an item's form", () => {
  const field = (current: string | null, onChange: (c: CategoryChoice | undefined) => void) => render(<CategoryField words={words} categories={data.items} current={current} onChange={onChange} />);
  it("says nothing until the person chooses; then a category, none, or a new one", () => {
    const seen: (CategoryChoice | undefined)[] = [];
    field(U(1), (c) => seen.push(c));
    const select = screen.getByLabelText("catalogue.cat.field");
    fireEvent.change(select, { target: { value: U(2) } });
    fireEvent.change(select, { target: { value: "" } });
    fireEvent.change(select, { target: { value: U(1) } }); // back to what it was: nothing to send
    fireEvent.change(select, { target: { value: "__new__" } });
    fireEvent.change(screen.getByPlaceholderText("catalogue.cat.new"), { target: { value: "  Tussar  " } });
    expect(seen).toEqual([{ id: U(2) }, null, undefined, undefined, { name: "Tussar" }]);
  });
});
