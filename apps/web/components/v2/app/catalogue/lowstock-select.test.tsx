import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined }) }));

import type { ManyActions, SendInput } from "./catalogue-types";
import { SelectShell } from "./SelectMode";

afterEach(cleanup);
const U = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const words = new Proxy({} as Record<string, string>, { get: (_t, k: string) => k });
const ok = { ok: true as const, state: "queued" as const, text: "queued", why: null, recordText: "r" };
const list = [1, 2, 3, 4, 5].map((n) => ({ id: U(n), name: `Item ${n}`, coverId: U(1000 + n), thumb: null, price: null }));
const send = vi.fn(async (_i: SendInput) => ok);
const a = {
  search: vi.fn(async () => ({ ok: true as const, items: [{ leadId: U(9001), customer: "Ravi", city: null, contactName: null, phoneLast4: "1234" }] })),
  send,
  openChats: vi.fn(async () => ({ ok: true as const, ids: [U(9001)] })),
  windowOf: vi.fn(async () => ({ ok: true as const, state: "open" as const })),
} as unknown as ManyActions;

// items 2 and 3 are low on stock AND listed: the "Running low" card (data-item on its rows, as LowStock.tsx does) comes before the list
const Page = () => (
  <SelectShell words={words} labels={["start", "loading", "failed"]} actions={a} items={list} outboxHref="/o">
    <section data-part="low-stock">
      <ul>
        {[2, 3].map((n) => (
          <li key={n} data-item={U(n)}>Running low: Item {n}</li>
        ))}
      </ul>
    </section>
    <ul>
      {list.map((i) => (
        <li key={i.id} data-item-row={i.id} className="relative">
          {i.name}
        </li>
      ))}
    </ul>
  </SelectShell>
);
const boxIn = (selector: string) => within(document.querySelector(selector) as HTMLElement).queryByRole("checkbox");

describe("Select: an item that is low on stock AND listed (28 Dec 2026)", () => {
  it("what is SENT is exactly what the person ticked (ids, photos, names, count), wherever the tick is drawn", async () => {
    render(<Page />);
    fireEvent.click(screen.getByRole("button", { name: "start" }));
    await screen.findByText("catalogue.sel.help");
    // the person ticks Item 2 where it is drawn for them, and Item 4 in the list
    const two = boxIn(`[data-part="low-stock"] [data-item="${U(2)}"]`) ?? boxIn(`[data-item-row="${U(2)}"]`);
    const four = boxIn(`[data-item-row="${U(4)}"]`);
    expect(two).not.toBeNull();
    fireEvent.click(two!);
    fireEvent.click(four!);
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.send" }));
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Ravi" } });
    fireEvent.click(await screen.findByText("Ravi", {}, { timeout: 2000 }));
    await waitFor(() => expect(screen.getByRole("button", { name: "catalogue.sel.go" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.go" }));
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1));
    const sent = send.mock.calls[0][0] as SendInput;
    expect(sent.photoIds).toEqual([U(1002), U(1004)]);
    expect(sent.text).toBe("Item 2\nItem 4");
    expect(sent.photoIds).toHaveLength(2); // the count
  });
  it("an item is drawn with ONE tick (never two, so it cannot be ticked twice or half)", async () => {
    render(<Page />);
    fireEvent.click(screen.getByRole("button", { name: "start" }));
    await screen.findByText("catalogue.sel.help");
    expect(screen.getAllByRole("checkbox")).toHaveLength(5);
  });
  it("WHERE the tick of a low-stock item is drawn: in the list (right) or in the Running low card (the bug)", async () => {
    render(<Page />);
    fireEvent.click(screen.getByRole("button", { name: "start" }));
    await screen.findByText("catalogue.sel.help");
    const inLow = boxIn(`[data-part="low-stock"] [data-item="${U(2)}"]`) !== null;
    const inList = boxIn(`[data-item-row="${U(2)}"]`) !== null;
    console.log(`LOW-STOCK ITEM 2: tick in the Running low card = ${inLow}, tick in the list = ${inList}`);
    expect({ inLow, inList }).toEqual({ inLow: false, inList: true }); // the tick is in the list, never in the Running low card
  });
});
