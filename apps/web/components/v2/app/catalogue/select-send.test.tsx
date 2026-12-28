import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined }) })); // the Select part reads the router for "Put in a category"

import type { ItemSummary } from "@/lib/api/catalogue";
import { batchesOf, tryKey, type Picked } from "@/lib/catalogue/select-send";

import type { ManyActions, SendInput } from "./catalogue-types";
import { priceText } from "@/lib/chats/photos";

import { SelectShell } from "./SelectMode";

afterEach(cleanup);
const U = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const item = (n: number, price: number | null = 450000): ItemSummary => ({ id: U(n), name: `Item ${n}`, price_paise: price, price_text: null, cover: { id: U(1000 + n), thumb_url: null } } as unknown as ItemSummary);
const items = (k: number) => Array.from({ length: k }, (_, i) => item(i + 1));
const words = new Proxy({} as Record<string, string>, { get: (_t, k: string) => k });
const ok = { ok: true as const, state: "queued" as const, text: "queued", why: null, recordText: "r" };

function actions(over: Partial<ManyActions> = {}): ManyActions & { send: ReturnType<typeof vi.fn> } {
  return {
    search: vi.fn(async () => ({ ok: true as const, items: [{ leadId: U(9001), customer: "Ravi", city: null, contactName: null, phoneLast4: "1234" }] })),
    send: vi.fn(async (_i: SendInput) => ok),
    openChats: vi.fn(async () => ({ ok: true as const, ids: [U(9001)] })),
    windowOf: vi.fn(async () => ({ ok: true as const, state: "open" as const })),
    ...over,
  } as unknown as ManyActions & { send: ReturnType<typeof vi.fn> };
}
const pickable = (i: ItemSummary) => ({ id: i.id, name: i.name, coverId: i.cover?.id ?? null, thumb: null, price: i.price_paise !== null ? priceText(i.price_paise) : null });
function Page({ list, a, load }: { list: ItemSummary[]; a: ManyActions; load?: React.ComponentProps<typeof SelectShell>["load"] }) {
  return (
    <SelectShell words={words} labels={["catalogue.sel.start", "catalogue.sel.loading", "catalogue.sel.loaderr"]} actions={a} items={list.map(pickable)} outboxHref="/o" load={load}>
      <ul>
        {list.map((i) => (
          <li key={i.id} data-item-row={i.id} className="relative">
            {i.name}
          </li>
        ))}
      </ul>
    </SelectShell>
  );
}
/** The first press of Select loads the bar and the send window (a separate part): wait until it is there. */
async function startSelect() {
  fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.start" }));
  await screen.findByText("catalogue.sel.help");
}

describe("batches", () => {
  it("12 items go as three messages of four, in order", async () => {
    const p = items(12).map((i) => ({ id: i.id, name: i.name, coverId: i.cover!.id, thumb: null, price: null }) as Picked);
    expect(batchesOf(p).map((b) => b.length)).toEqual([4, 4, 4]);
    expect(batchesOf(p)[1][0].name).toBe("Item 5");
  });
  it("the same choice is the same try; any change is a new one", async () => {
    const p = [{ id: "a", name: "A", coverId: "c", thumb: null, price: null }] as Picked[];
    expect(tryKey("l", "en", false, true, p)).toBe(tryKey("l", "en", false, true, p));
    expect(tryKey("l", "en", true, true, p)).not.toBe(tryKey("l", "en", false, true, p));
  });
});

describe("Select on the catalogue", () => {
  it("draws no tick until Select is pressed, then a bar says how many are chosen", async () => {
    render(<Page list={items(3)} a={actions()} />);
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
    await startSelect();
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes).toHaveLength(3);
    fireEvent.click(boxes[0]);
    fireEvent.click(boxes[2]);
    expect(screen.getByText("catalogue.sel.count")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "catalogue.sel.send" })).toBeInTheDocument();
  });
  it("an item without a photo cannot be ticked", async () => {
    const bare = { ...item(1), cover: null } as unknown as ItemSummary;
    render(<Page list={[bare]} a={actions()} />);
    await startSelect();
    expect(screen.getByRole("checkbox")).toBeDisabled();
  });
  it("stops at 12", async () => {
    render(<Page list={items(13)} a={actions()} />);
    await startSelect();
    for (const b of screen.getAllByRole("checkbox")) fireEvent.click(b);
    expect(screen.getAllByRole("checkbox").filter((b) => (b as HTMLInputElement).checked)).toHaveLength(12);
  });
});

async function open(a: ManyActions, n: number) {
  render(<Page list={items(n)} a={a} />);
  await startSelect();
  for (const b of screen.getAllByRole("checkbox")) fireEvent.click(b);
  fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.send" }));
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Ravi" } });
  const hit = await screen.findByText("Ravi", {}, { timeout: 2000 });
  fireEvent.click(hit);
}

describe("Send to a customer", () => {
  it("5 items go as two messages with their own ids, photos and names; one customer", async () => {
    const a = actions();
    await open(a, 5);
    await waitFor(() => expect(screen.getByRole("button", { name: "catalogue.sel.go" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.go" }));
    await waitFor(() => expect(a.send).toHaveBeenCalledTimes(2));
    const [one, two] = a.send.mock.calls.map((c) => c[0] as SendInput);
    expect(one.photoIds).toHaveLength(4);
    expect(two.photoIds).toHaveLength(1);
    expect(one.messageId).not.toBe(two.messageId);
    expect(one.leadId).toBe(two.leadId);
    expect(one.text).toBe("Item 1\nItem 2\nItem 3\nItem 4");
    expect(one.text).not.toContain("₹");
  });
  it("adds the price only when ticked, and says which items have none", async () => {
    const a = actions();
    render(
      <Page list={[item(1), item(2, null)]} a={a} />,
    );
    await startSelect();
    for (const b of screen.getAllByRole("checkbox")) fireEvent.click(b);
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.send" }));
    fireEvent.click(screen.getByLabelText("catalogue.sel.price"));
    expect(screen.getByText("catalogue.sel.price.missing")).toBeInTheDocument();
    expect(document.querySelector('[data-batch="1"]')?.textContent).toContain("Item 1: ₹4,500");
    expect(document.querySelector('[data-batch="1"]')?.textContent).not.toContain("Item 2:");
  });
  it("a closed chat is said before anything is sent and Send stays off", async () => {
    const a = actions({ windowOf: vi.fn(async () => ({ ok: true as const, state: "closed" as const })) });
    await open(a, 2);
    expect(await screen.findByRole("alert")).toHaveTextContent("catalogue.sel.chat.closed");
    expect(screen.getByRole("button", { name: "catalogue.sel.go" })).toBeDisabled();
    expect(a.send).not.toHaveBeenCalled();
  });
  it("a failure on the second message stops there; Try again sends only that one, with the SAME id", async () => {
    const send = vi.fn().mockResolvedValueOnce(ok).mockResolvedValueOnce({ ok: false, error: "boom" }).mockResolvedValueOnce(ok);
    const a = actions({ send } as unknown as Partial<ManyActions>);
    await open(a, 6);
    await waitFor(() => expect(screen.getByRole("button", { name: "catalogue.sel.go" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.go" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "catalogue.sel.retry" })).toBeEnabled());
    expect(send).toHaveBeenCalledTimes(2);
    expect(screen.getByText("catalogue.sel.failed.names")).toBeInTheDocument();
    const secondId = (send.mock.calls[1][0] as SendInput).messageId;
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.retry" }));
    await waitFor(() => expect(send).toHaveBeenCalledTimes(3));
    expect((send.mock.calls[2][0] as SendInput).messageId).toBe(secondId);
    expect((send.mock.calls[2][0] as SendInput).photoIds).toHaveLength(2);
    await waitFor(() => expect(screen.getByText("catalogue.sel.done")).toBeInTheDocument());
  });
});

describe("Select: the bar and the button above it", () => {
  it("shows one Cancel at a time: the top button gives way to the bar once something is ticked", async () => {
    render(<Page list={items(3)} a={actions()} />);
    await startSelect();
    expect(screen.getAllByRole("button", { name: "catalogue.sel.cancel" })).toHaveLength(1); // nothing ticked yet: the top one
    fireEvent.click(screen.getAllByRole("checkbox")[0]);
    const cancels = screen.getAllByRole("button", { name: "catalogue.sel.cancel" });
    expect(cancels).toHaveLength(1);
    expect(cancels[0]).toHaveAttribute("data-part", "select-cancel"); // the one in the bar
  });
});

describe("Select loads its bar and send window on the first press", () => {
  it("shows that it is loading, and a load that fails says so and the same press tries again", async () => {
    const real = () => import("./SelectLive");
    let calls = 0;
    const load = vi.fn(async () => {
      calls++;
      if (calls === 1) throw new Error("offline");
      return real();
    });
    render(<Page list={items(2)} a={actions()} load={load} />);
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.start" }));
    expect(screen.getByRole("button", { name: "catalogue.sel.loading" })).toBeDisabled();
    expect(await screen.findByRole("alert")).toHaveTextContent("catalogue.sel.loaderr");
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0); // nothing half-on
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.start" }));
    await screen.findByText("catalogue.sel.help");
    expect(load).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getAllByRole("checkbox")).toHaveLength(2);
  });
  it("loads the part once: a second Select does not load again", async () => {
    const load = vi.fn(() => import("./SelectLive"));
    render(<Page list={items(2)} a={actions()} load={load} />);
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.start" }));
    await screen.findByText("catalogue.sel.help");
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "catalogue.sel.start" }));
    await screen.findByText("catalogue.sel.help");
    expect(load).toHaveBeenCalledTimes(1);
  });
});
