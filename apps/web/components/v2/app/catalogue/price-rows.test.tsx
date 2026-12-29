import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import appJson from "@/i18n/strings/app.json";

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
const Q0 = { quotesUpdated: false, quotesReason: null as string | null, quotesMissing: [] as { kind: string; id: string; missing: string[] }[] };
const ok = (rows = 1): SaveOut => ({ ok: true, rows: Array.from({ length: rows }, (_, i) => ({ kind: "catalogue", id: U(i + 1), result: "saved" as const, reason: null, pricePaise: null })), quotes: Q0 });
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
    expect(await screen.findByText(/pl\.rows\.saved/)).not.toHaveTextContent("pl.rows.quotes"); // no guess any more: only what the quote store said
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
  const fallback = <PriceRowsStatic words={words} items={rowsOf} canSave moreHref={null} />;
  const props = { words, items: rowsOf, canSave: true, save: vi.fn() as never, securityHref: "/s", moreHref: null, failedText: "FAILED", retryText: "AGAIN", retryClass: "btn", fallback };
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

/* ---- Review of 29 Dec 2026 (each of these fails on 95f5c724c) ---- */
import * as React from "react";
const good = (over: Partial<typeof Q0> = {}): SaveOut => ({ ok: true, rows: [], quotes: { ...Q0, ...over } });
const mount = (list: PriceItem[], save = vi.fn(async () => good())) => {
  const view = render(<PriceRows words={words} items={list} save={save as never} canSave securityHref="/s" moreHref={null} />);
  return { ...view, save, again: (next: PriceItem[]) => view.rerender(<PriceRows words={words} items={next} save={save as never} canSave securityHref="/s" moreHref={null} />) };
};

describe("rows after a refresh of the list (MUST 2)", () => {
  it("a new item in the refreshed list does not crash the page and the typed prices stay", () => {
    const { again } = mount(items);
    fireEvent.change(input(1), { target: { value: "7500" } });
    fireEvent.change(input(2), { target: { value: "1250" } });
    again([...items, { id: U(4), name: "New sari", thumb: null, price: "", band: null }]);
    expect(document.querySelectorAll('[data-part="price-list-rows"] li')).toHaveLength(4);
    expect(input(1).value).toBe("7500");
    expect(input(2).value).toBe("1250");
    expect(input(3).value).toBe("");
  });
  it("a price changed elsewhere shows as saved, and typing the old price counts as a change", () => {
    const { again } = mount(items);
    again(items.map((i) => (i.id === U(1) ? { ...i, price: "4800" } : i)));
    expect(input(0).value).toBe("4800");
    fireEvent.change(input(0), { target: { value: "4500" } });
    expect(screen.getByRole("button", { name: "pl.rows.save.n" })).toBeEnabled();
  });
  it("after Save all the refreshed list gives the saved prices and the rows are clean", async () => {
    const { save, again } = mount(items);
    fireEvent.change(input(1), { target: { value: "7500" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    again(items.map((i) => (i.id === U(2) ? { ...i, price: "7500" } : i)));
    expect(input(1).value).toBe("7500");
    expect(document.querySelector('[data-row="' + U(2) + '"]')).not.toHaveAttribute("data-changed");
  });
});

describe("the sentence about quotes (5)", () => {
  const typeAndSave = async (save: ReturnType<typeof vi.fn>) => {
    mount(items, save as never);
    fireEvent.change(input(1), { target: { value: "7500" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    return screen.findByText(/pl\.rows\.saved/);
  };
  it("a business without quotes: no sentence at all", async () => {
    const line = await typeAndSave(vi.fn(async () => good({ quotesReason: "quotes_off" })));
    expect(line.textContent).not.toMatch(/pl\.rows\.(q\.|quotes)/);
  });
  it("items that lack a smallest quantity are named plainly", async () => {
    const line = await typeAndSave(vi.fn(async () => good({ quotesReason: "none_ready", quotesMissing: [{ kind: "catalogue", id: U(1), missing: ["min_qty"] }, { kind: "catalogue", id: U(2), missing: ["min_qty", "gst"] }] })));
    expect(line.textContent).toContain("pl.rows.q.minqty");
    expect(line.textContent).toContain("pl.rows.q.gst.one");
    expect(line.textContent).not.toContain("pl.rows.q.follow");
  });
  it("when the quote store followed: 'new quotes use these prices'", async () => {
    const line = await typeAndSave(vi.fn(async () => good({ quotesUpdated: true })));
    expect(line.textContent).toContain("pl.rows.q.follow");
    expect(line.textContent).not.toContain("pl.rows.quotes");
  });
});

describe("the fields behind More (only when the API sent the three saved values)", () => {
  const withFields: PriceItem[] = [
    { id: U(1), name: "Red pattu", thumb: null, price: "4500", band: null, fields: { gstBps: 500, gstIncluded: false, minQty: null } },
    { id: U(2), name: "Blue silk", thumb: null, price: "6000", band: null }, // an older API: no keys, no More
    { id: U(3), name: "Green cotton", thumb: null, price: "300", band: null, fields: { gstBps: null, gstIncluded: null, minQty: 10 } },
  ];
  it("shows More only on rows that have the saved values, and the saved values in it (null = not set)", () => {
    mount(withFields);
    expect(document.querySelectorAll('[data-part="row-more"]')).toHaveLength(2);
    fireEvent.click(document.querySelectorAll('[data-part="row-more"]')[0]);
    const f = document.querySelector('[data-part="row-fields"]') as HTMLElement;
    expect((f.querySelector('input[inputmode="decimal"]') as HTMLInputElement).value).toBe("5");
    expect((f.querySelector("select") as HTMLSelectElement).value).toBe("no");
    expect((f.querySelector('input[inputmode="numeric"]') as HTMLInputElement).value).toBe("");
  });
  it("sends only the keys that changed (a left-out key keeps the saved value) and never a null for an untouched field", async () => {
    const { save } = mount(withFields);
    fireEvent.click(document.querySelectorAll('[data-part="row-more"]')[0]);
    const f = document.querySelector('[data-part="row-fields"]') as HTMLElement;
    fireEvent.change(f.querySelector('input[inputmode="numeric"]') as HTMLInputElement, { target: { value: "20" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const [, rows, fields] = save.mock.calls[0] as unknown as [string, unknown[], boolean];
    expect(fields).toBe(true);
    expect(rows).toEqual([{ id: U(1), min_qty: 20 }]);
  });
  it("a wrong rate or quantity is marked and Save all stays off", () => {
    mount(withFields);
    fireEvent.click(document.querySelectorAll('[data-part="row-more"]')[0]);
    const f = document.querySelector('[data-part="row-fields"]') as HTMLElement;
    fireEvent.change(f.querySelector('input[inputmode="decimal"]') as HTMLInputElement, { target: { value: "12.25" } });
    expect(screen.getByRole("alert")).toHaveTextContent("pl.rows.f.bad");
    expect(screen.getByRole("button", { name: "pl.rows.save.n" })).toBeDisabled();
  });
  it("'Smallest quantity for all items without one' sends only min_qty for the items without one", async () => {
    const { save } = mount(withFields);
    const bar = document.querySelector('[data-part="bulk-min"]') as HTMLElement;
    expect(bar).not.toBeNull();
    fireEvent.change(bar.querySelector("input") as HTMLInputElement, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.bulk.save" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const [, rows, fields] = save.mock.calls[0] as unknown as [string, unknown[], boolean];
    expect(fields).toBe(true);
    expect(rows).toEqual([{ id: U(1), min_qty: 5 }]); // item 3 has one already, item 2 has no fields
  });
});

/* ---- Third look, 29 Dec 2026 (fails on 012a76f31) ---- */
describe("the sentences after a save tell the truth", () => {
  const both: PriceItem[] = [
    { id: U(1), name: "Red pattu", thumb: null, price: "4500", band: null, fields: { gstBps: null, gstIncluded: null, minQty: null } },
    { id: U(2), name: "Blue silk", thumb: null, price: "6000", band: null, fields: { gstBps: 500, gstIncluded: false, minQty: null } },
  ];
  const open = (n: number) => fireEvent.click(document.querySelectorAll('[data-part="row-more"]')[n]);
  const qty = (n: number, v: string) => fireEvent.change(document.querySelectorAll('[data-part="row-fields"]')[n].querySelector('input[inputmode="numeric"]') as HTMLInputElement, { target: { value: v } });
  const twoCalls = (first: SaveOut, second: SaveOut) => vi.fn(async (_id: string, _rows: unknown, fields?: boolean) => (fields ? second : first));
  const goSave = async () => {
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    return screen.findByText(/pl\.rows\.(saved|partial)/);
  };
  it("the first call's answer is not thrown away: A lacks GST and quantity, B's quantity is set: the screen does NOT say 'New quotes use these prices'", async () => {
    const save = twoCalls(good({ quotesMissing: [{ kind: "catalogue", id: U(1), missing: ["gst", "min_qty"] }] }), good({ quotesUpdated: true }));
    mount(both, save as never);
    fireEvent.change(input(0), { target: { value: "4600" } });
    open(1);
    qty(0, "10");
    const line = await goSave();
    expect(line.textContent).toContain("pl.rows.q.minqty.one");
    expect(line.textContent).toContain("pl.rows.q.gst.one");
    expect(line.textContent).not.toContain("pl.rows.q.follow");
  });
  it("a later call that touched the item clears what the earlier call said about it", async () => {
    const save = twoCalls(good({ quotesMissing: [{ kind: "catalogue", id: U(2), missing: ["min_qty"] }] }), good({ quotesUpdated: true }));
    mount(both, save as never);
    fireEvent.change(input(1), { target: { value: "6100" } });
    open(1);
    qty(0, "5"); // item 2 (the only open panel) gets its quantity in the second call
    const line = await goSave();
    expect(line.textContent).toContain("pl.rows.q.follow");
    expect(line.textContent).not.toContain("pl.rows.q.minqty");
  });
  it("an item without a price is named; too many prices is one plain sentence", async () => {
    mount(items, vi.fn(async () => good({ quotesMissing: [{ kind: "catalogue", id: U(3), missing: ["price"] }] })) as never);
    fireEvent.change(input(1), { target: { value: "7500" } });
    expect((await goSave()).textContent).toContain("pl.rows.q.price.one");
    cleanup();
    mount(items, vi.fn(async () => good({ quotesReason: "too_many_rows" })) as never);
    fireEvent.change(input(1), { target: { value: "7500" } });
    expect((await goSave()).textContent).toContain("pl.rows.q.many");
  });
  it("prices saved, the second call refused: 'The prices are saved. GST and smallest quantity are not saved yet.' and the typed fields stay", async () => {
    const save = twoCalls(good(), { ok: false, error: "refused", rows: [{ kind: "catalogue", id: U(1), result: "refused", reason: "removed", pricePaise: null }] });
    mount(both, save as never);
    fireEvent.change(input(0), { target: { value: "4600" } });
    open(0);
    qty(0, "20");
    const line = await goSave();
    expect(line.textContent).toContain("pl.rows.partial");
    expect(line.textContent).not.toContain("pl.rows.refused");
    expect((document.querySelector('[data-part="row-fields"] input[inputmode="numeric"]') as HTMLInputElement).value).toBe("20");
  });
  it("only GST fields saved: 'Saved.' (never 'Saved 2 prices'); one price: singular", async () => {
    mount(both, vi.fn(async () => good()) as never);
    open(0);
    qty(0, "20");
    expect((await goSave()).textContent).toBe("pl.rows.saved.fields");
    cleanup();
    mount(items, vi.fn(async () => good()) as never);
    fireEvent.change(input(1), { target: { value: "7500" } });
    expect((await goSave()).textContent).toContain("pl.rows.saved.one");
  });
});

/* ---- Planner's points 3 and 4, 29 Dec 2026 (fail on 1bcff84ef) ---- */
describe("an answer kept across presses, and a two-step refusal after the prices were saved", () => {
  const fieldItems: PriceItem[] = [
    { id: U(1), name: "Red pattu", thumb: null, price: "4500", band: null, fields: { gstBps: null, gstIncluded: null, minQty: null } },
    { id: U(2), name: "Blue silk", thumb: null, price: "6000", band: null, fields: { gstBps: 500, gstIncluded: false, minQty: null } },
  ];
  const panel = (n: number) => document.querySelectorAll('[data-part="row-more"]')[n] as HTMLElement;
  const qtyIn = (n: number, v: string) => fireEvent.change(document.querySelectorAll('[data-part="row-fields"]')[n].querySelector('input[inputmode="numeric"]') as HTMLInputElement, { target: { value: v } });
  const press = async () => {
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    return screen.findByText(/pl\.rows\.(saved|partial)/);
  };
  it("press 1 saved the prices (item 1 lacks GST and quantity), the fields call failed; press 2 saves item 2's quantity: the screen still names item 1 and does NOT say 'New quotes use these prices'", async () => {
    let fieldCalls = 0;
    const save = vi.fn(async (_id: string, _rows: unknown, fields?: boolean): Promise<SaveOut> => {
      if (!fields) return good({ quotesMissing: [{ kind: "catalogue", id: U(1), missing: ["gst", "min_qty"] }] });
      return ++fieldCalls === 1 ? { ok: false, error: "down" } : good({ quotesUpdated: true });
    });
    mount(fieldItems, save as never);
    fireEvent.change(input(0), { target: { value: "4600" } });
    fireEvent.click(panel(1));
    qtyIn(0, "5");
    expect((await press()).textContent).toContain("pl.rows.partial");
    const second = await press().then(() => screen.findByText(/pl\.rows\.saved/));
    expect(second.textContent).toContain("pl.rows.q.minqty.one");
    expect(second.textContent).toContain("pl.rows.q.gst.one");
    expect(second.textContent).not.toContain("pl.rows.q.follow");
  });
  it("two-step refused on the second call: the message gives the reason AND the Open Security button stays", async () => {
    const save = vi.fn(async (_id: string, _rows: unknown, fields?: boolean): Promise<SaveOut> => (fields ? { ok: false, error: "mfa" } : good()));
    mount(fieldItems, save as never);
    fireEvent.change(input(0), { target: { value: "4600" } });
    fireEvent.click(panel(0));
    qtyIn(0, "5");
    const line = await press();
    expect(line.textContent).toContain("pl.rows.partial.mfa"); // its own two-step text, never "...Nothing was saved."
    expect(line.textContent).not.toContain("pl.rows.err.mfa");
    expect(screen.getByRole("link", { name: "today.err.mfa.link" })).toHaveAttribute("href", "/s");
  });
});

/* ---- Review of batch 3, 29 Dec 2026 ---- */
describe("the server's fresh answer is shown as it is (MUST 1)", () => {
  const withF = (f: { gstBps: number | null; gstIncluded: boolean | null; minQty: number | null }): PriceItem[] => [{ id: U(1), name: "Red pattu", thumb: null, price: "10", band: null, fields: f }];
  const more = () => fireEvent.click(document.querySelector('[data-part="row-more"]') as HTMLElement);
  const field = (kind: "decimal" | "numeric", v: string) => fireEvent.change(document.querySelector(`[data-part="row-fields"] input[inputmode="${kind}"]`) as HTMLInputElement, { target: { value: v } });
  const go = async () => {
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    return screen.findByText(/pl\.rows\.saved/);
  };
  it("Item 10, GST 5 % included, minimum 1: the GST rate is emptied, Save all, the server says gst is missing: the screen says so, not 'New quotes use these prices'", async () => {
    const save = vi.fn(async () => good({ quotesMissing: [{ kind: "catalogue", id: U(1), missing: ["gst"] }] }));
    mount(withF({ gstBps: 500, gstIncluded: true, minQty: 1 }), save as never);
    more();
    field("decimal", "");
    const line = await go();
    expect(line.textContent).toContain("pl.rows.q.gst.one");
    expect(line.textContent).not.toContain("pl.rows.q.follow");
  });
  it("the smallest quantity is emptied: the server says min_qty is missing: named", async () => {
    const save = vi.fn(async () => good({ quotesMissing: [{ kind: "catalogue", id: U(1), missing: ["min_qty"] }] }));
    mount(withF({ gstBps: 500, gstIncluded: true, minQty: 1 }), save as never);
    more();
    field("numeric", "");
    const line = await go();
    expect(line.textContent).toContain("pl.rows.q.minqty.one");
    expect(line.textContent).not.toContain("pl.rows.q.follow");
  });
  it("GST was cleared in another tab (the rows here still show it): the price is saved, the server says gst is missing: named", async () => {
    const save = vi.fn(async () => good({ quotesMissing: [{ kind: "catalogue", id: U(1), missing: ["gst"] }] }));
    mount(withF({ gstBps: 500, gstIncluded: true, minQty: 1 }), save as never);
    fireEvent.change(input(0), { target: { value: "12" } });
    const line = await go();
    expect(line.textContent).toContain("pl.rows.q.gst.one");
    expect(line.textContent).not.toContain("pl.rows.q.follow");
  });
});

describe("what earlier presses said is kept only while it is still true", () => {
  const two: PriceItem[] = [
    { id: U(1), name: "Red pattu", thumb: null, price: "4500", band: null, fields: { gstBps: null, gstIncluded: null, minQty: null } },
    { id: U(2), name: "Blue silk", thumb: null, price: "6000", band: null, fields: { gstBps: 500, gstIncluded: false, minQty: 1 } },
  ];
  const run = async (next: PriceItem[]) => {
    let call = 0;
    const save = vi.fn(async (_id: string, _r: unknown, fields?: boolean): Promise<SaveOut> => {
      if (!fields) return good({ quotesMissing: [{ kind: "catalogue", id: U(1), missing: ["gst", "min_qty"] }] });
      return ++call === 1 ? { ok: false, error: "down" } : good({ quotesUpdated: true });
    });
    const { again } = mount(two, save as never);
    fireEvent.change(input(0), { target: { value: "4600" } });
    fireEvent.click(document.querySelectorAll('[data-part="row-more"]')[1]);
    fireEvent.change(document.querySelector('[data-part="row-fields"] input[inputmode="numeric"]') as HTMLInputElement, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    await screen.findByText(/pl\.rows\.partial/);
    again(next);
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    return screen.findByText(/pl\.rows\.saved/);
  };
  it("still lacking: named again on the next press", async () => {
    expect((await run(two)).textContent).toContain("pl.rows.q.gst.one");
  });
  it("fixed since (it has its GST and quantity now): not named", async () => {
    const fixed = two.map((i) => (i.id === U(1) ? { ...i, price: "4600", fields: { gstBps: 500, gstIncluded: true, minQty: 3 } } : i));
    const line = await run(fixed);
    expect(line.textContent).not.toContain("pl.rows.q.gst");
    expect(line.textContent).not.toContain("pl.rows.q.minqty");
  });
  it("removed from the list after the first press: not counted", async () => {
    const line = await run(two.filter((i) => i.id !== U(1)));
    expect(line.textContent).not.toContain("pl.rows.q.gst");
  });
  it("'more than 1,000 prices' does not stay after a later good answer", async () => {
    const save = vi.fn(async (): Promise<SaveOut> => (save.mock.calls.length === 1 ? good({ quotesReason: "too_many_rows" }) : good({ quotesUpdated: true })));
    mount(items, save as never);
    fireEvent.change(input(1), { target: { value: "7500" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    expect((await screen.findByText(/pl\.rows\.saved/)).textContent).toContain("pl.rows.q.many");
    fireEvent.change(input(2), { target: { value: "300" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(document.body.textContent).not.toContain("pl.rows.q.many"));
  });
});

describe("a two-step or invalid refusal after the prices were saved never says 'Nothing was saved'", () => {
  it("has its own text for each reason, none of them with that sentence (English texts)", () => {
    const app = appJson as unknown as Record<string, { en: string }>;
    for (const k of ["pl.rows.partial", "pl.rows.partial.mfa", "pl.rows.partial.invalid", "pl.rows.partial.forbidden", "pl.rows.partial.down"]) {
      expect(app[k].en, k).toContain("The prices are saved.");
      expect(app[k].en, k).not.toMatch(/Nothing was saved/);
    }
  });
  it("invalid on the second call: its own text and no Security button", async () => {
    const save = vi.fn(async (_id: string, _r: unknown, fields?: boolean): Promise<SaveOut> => (fields ? { ok: false, error: "invalid" } : good()));
    mount([{ id: U(1), name: "Red pattu", thumb: null, price: "4500", band: null, fields: { gstBps: null, gstIncluded: null, minQty: null } }], save as never);
    fireEvent.change(input(0), { target: { value: "4600" } });
    fireEvent.click(document.querySelector('[data-part="row-more"]') as HTMLElement);
    fireEvent.change(document.querySelector('[data-part="row-fields"] input[inputmode="numeric"]') as HTMLInputElement, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "pl.rows.save.n" }));
    const line = await screen.findByText(/pl\.rows\.partial/);
    expect(line.textContent).toBe("pl.rows.partial.invalid");
    expect(screen.queryByRole("link", { name: "today.err.mfa.link" })).toBeNull();
  });
});
