import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PriceRowsStatic } from "./PriceRowsStatic";
import { PriceRows, type PriceItem, type SaveOut } from "./PriceRows";

afterEach(cleanup);
const U = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const items: PriceItem[] = [
  { id: U(1), name: "Red pattu", thumb: null, price: "4500", band: null },
  { id: U(2), name: "Blue silk", thumb: null, price: "", band: "₹5,000 to ₹10,000" },
  { id: U(3), name: "Green cotton", thumb: null, price: "", band: null },
];
const words = new Proxy({} as Record<string, string>, { get: (_t, k: string) => k });
const ok = (rows = 1): SaveOut => ({ ok: true, rows: Array.from({ length: rows }, (_, i) => ({ kind: "catalogue", id: U(i + 1), result: "saved" as const, reason: null, pricePaise: null })), quotesUpdated: false });
const show = (save = vi.fn(async () => ok()), canSave = true) => render(<PriceRows words={words} items={items} save={save} canSave={canSave} securityHref="/s" moreHref={null} />);
const input = (n: number) => document.querySelectorAll<HTMLInputElement>('[data-part="price-list-rows"] input')[n];

describe("the price rows", () => {
  it("draws every item with one field; only what the Owner typed counts as changed; empty stays empty", () => {
    show();
    expect(document.querySelectorAll('[data-part="price-list-rows"] li')).toHaveLength(3);
    expect(input(0).value).toBe("4500"); // the Owner's own price, not a guess
    expect(input(1).value).toBe("");
    expect(screen.queryByRole("button", { name: /pl\.rows\.save/ })).toBeNull(); // nothing changed: no bar, so it never lies over a row
    fireEvent.change(input(1), { target: { value: "7,500" } });
    expect(screen.getByRole("button", { name: "pl.rows.save.n" })).toBeEnabled();
    expect(document.querySelector('[data-row="' + U(2) + '"]')).toHaveAttribute("data-changed", "yes");
    expect(document.querySelector('[data-row="' + U(3) + '"]')).not.toHaveAttribute("data-changed");
  });
  it("a wrong amount is marked and Save all stays off", () => {
    show();
    fireEvent.change(input(1), { target: { value: "abc" } });
    expect(screen.getByText("pl.rows.bad")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "pl.rows.save.n" })).toBeDisabled();
    fireEvent.change(input(1), { target: { value: "0.5" } }); // under ₹1
    expect(screen.getByRole("button", { name: "pl.rows.save.n" })).toBeDisabled();
  });
  it("the filter shows only the items without a price", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.noprice" }));
    expect(document.querySelectorAll('[data-part="price-list-rows"] li')).toHaveLength(2);
  });
  it("a cleared field goes back to the price it had", () => {
    show();
    fireEvent.change(input(0), { target: { value: "" } });
    fireEvent.blur(input(0));
    expect(input(0).value).toBe("4500");
  });
  it("saves only the changed rows in paise, says that quotes are not updated yet, and the page is clean again", async () => {
    const save = vi.fn(async () => ok(2));
    show(save);
    fireEvent.change(input(1), { target: { value: "7500" } });
    fireEvent.change(input(2), { target: { value: "1,250.50" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const [id, rows] = save.mock.calls[0] as unknown as [string, { id: string; price_paise: number }[]];
    expect(id).toMatch(/^[0-9a-f-]{36}$/);
    expect(rows).toEqual([{ id: U(2), price_paise: 750000 }, { id: U(3), price_paise: 125050 }]);
    expect(await screen.findByText(/pl\.rows\.saved/)).toHaveTextContent("pl.rows.quotes");
    expect(screen.getByText("pl.rows.save")).toBeInTheDocument(); // nothing changed any more
  });
  it("one refused row saves nothing: the row says why, the values stay, and the retry uses the same id", async () => {
    const save = vi.fn().mockResolvedValueOnce({ ok: false, error: "refused", rows: [{ kind: "catalogue", id: U(2), result: "refused", reason: "removed", pricePaise: null }, { kind: "catalogue", id: U(3), result: "not_saved", reason: null, pricePaise: null }] }).mockResolvedValueOnce(ok(2));
    show(save as never);
    fireEvent.change(input(1), { target: { value: "7500" } });
    fireEvent.change(input(2), { target: { value: "300" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    expect(await screen.findByText("pl.rows.refused")).toBeInTheDocument();
    expect(screen.getByText("pl.rows.reason.removed")).toBeInTheDocument();
    expect(input(1).value).toBe("7500");
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    expect(save.mock.calls[1][0]).toBe(save.mock.calls[0][0]);
  });
  it("a lost answer says so and the second press replays with the same id", async () => {
    const save = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValueOnce(ok());
    show(save as never);
    fireEvent.change(input(1), { target: { value: "7500" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    expect(await screen.findByText("pl.rows.err.down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    expect(save.mock.calls[1][0]).toBe(save.mock.calls[0][0]);
  });
  it("asks before the tab is closed while prices are not saved, and not otherwise", () => {
    show();
    const closing = () => {
      const e = new Event("beforeunload", { cancelable: true });
      window.dispatchEvent(e);
      return e.defaultPrevented;
    };
    expect(closing()).toBe(false);
    fireEvent.change(input(1), { target: { value: "7500" } });
    expect(closing()).toBe(true);
  });
  it("someone who is not the Owner reads the prices and has no Save", () => {
    show(vi.fn(), false);
    expect(screen.queryByRole("button", { name: /pl\.rows\.save/ })).toBeNull();
    expect(screen.getByText("pl.rows.owner")).toBeInTheDocument();
    expect(input(0).readOnly).toBe(true);
  });
  it("more than 100 changed rows go in several calls, each with its own id", async () => {
    const many: PriceItem[] = Array.from({ length: 105 }, (_, i) => ({ id: U(i + 1), name: `Item ${i + 1}`, thumb: null, price: "", band: null }));
    const save = vi.fn(async (_id: string, rows: { id: string }[]) => ok(rows.length));
    render(<PriceRows words={words} items={many} save={save as never} canSave securityHref="/s" moreHref={null} />);
    for (const el of document.querySelectorAll<HTMLInputElement>('[data-part="price-list-rows"] input')) fireEvent.change(el, { target: { value: "10" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" })));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    expect(save.mock.calls[0][1]).toHaveLength(100);
    expect(save.mock.calls[1][1]).toHaveLength(5);
    expect(save.mock.calls[0][0]).not.toBe(save.mock.calls[1][0]);
  });
});

describe("the lazy price rows (server rows first, fields after)", () => {
  const rowsOf = [
    { id: "id-1", name: "Teak bed", thumb: null, price: "45000", band: null },
    { id: "id-2", name: "Sofa set", thumb: null, price: "", band: "₹20,000 to ₹30,000" },
  ] as never[];
  const fallback = (note: React.ReactNode) => <PriceRowsStatic words={words} items={rowsOf} canSave moreHref={null}>{note}</PriceRowsStatic>;
  const props = { words, items: rowsOf, canSave: true, save: vi.fn() as never, securityHref: "/s", moreHref: null, failedText: "FAILED", retryText: "AGAIN", fallback };
  it("draws the prices as plain text at once (no field to type into), then the fields take their place", async () => {
    const { PriceRowsLazy } = await import("./PriceRowsLazy");
    const { container } = render(<PriceRowsLazy {...props} />);
    expect(container.querySelector('[data-part="price-rows-static"]')).not.toBeNull();
    expect(container.textContent).toContain("₹45,000");
    expect(container.textContent).toContain("Sofa set");
    expect(screen.queryAllByRole("textbox")).toHaveLength(0);
    await waitFor(() => expect(container.querySelector('[data-part="price-rows-static"]')).toBeNull());
    expect(screen.getAllByRole("textbox")).toHaveLength(2);
  });
  it("if the script cannot be loaded the prices stay readable, with a Try again that loads it", async () => {
    vi.resetModules();
    let fail = true;
    vi.doMock("./PriceRows", async (orig) => {
      if (fail) throw new Error("offline");
      return orig();
    });
    const { PriceRowsLazy } = await import("./PriceRowsLazy");
    const { container } = render(<PriceRowsLazy {...props} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("FAILED");
    expect(container.textContent).toContain("₹45,000");
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "AGAIN" }));
    await waitFor(() => expect(screen.getAllByRole("textbox")).toHaveLength(2));
    vi.doUnmock("./PriceRows");
  });
});
