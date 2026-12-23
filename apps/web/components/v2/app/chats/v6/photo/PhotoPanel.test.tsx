import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));

import { BASE, IDS, WORDS, fakeSendActions, item } from "../../../catalogue/catalogue-test-kit";

import { PhotoPanel, type PhotoPanelActions } from "./PhotoPanel";

afterEach(cleanup);
const LEAD = "22222222-aaaa-4aaa-8aaa-000000000001";
const ITEMS = [{ id: IDS.ITEM_A, name: "DEMO Maroon Kanchi pattu", cover: { thumb_url: "https://img.example.test/a.jpg", width: 4, height: 5 }, photoCount: 2 }];
const acts = (over: Partial<PhotoPanelActions> = {}): PhotoPanelActions => ({
  open: vi.fn(async () => ({ ok: true as const, words: WORDS, items: ITEMS, next: null })),
  photos: vi.fn(async () => ({ ok: true as const, photos: item().photos })),
  send: fakeSendActions(),
  ...over,
});
const show = (a: PhotoPanelActions, sendNow = true) =>
  render(<PhotoPanel label="Send a photo from your catalogue" closeLabel="Close" backLabel="Choose another one" moreLabel="Show more" noneLabel="Nothing in your catalogue has a photo yet." actions={a} leadId={LEAD} name="Ravi Kumar" sendNow={sendNow} outboxHref={`${BASE}/outbox`} todayHref={BASE} onClose={vi.fn()} />);

describe("Send a photo in a chat", () => {
  it("reads the catalogue only when opened, then the chosen item's photos; the existing send form goes to THIS chat (no customer search)", async () => {
    const a = acts();
    await act(async () => void show(a));
    expect(a.open).toHaveBeenCalledWith(null);
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: /DEMO Maroon Kanchi pattu/ })));
    expect(a.photos).toHaveBeenCalledWith(IDS.ITEM_A);
    expect(screen.queryByLabelText("Find a customer")).toBeNull();
    expect(document.querySelector('[data-part="send"]')).not.toBeNull();
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send to the outbox" })));
    expect(a.send.send).toHaveBeenCalledWith(expect.objectContaining({ leadId: LEAD, itemId: IDS.ITEM_A, sendNow: true }));
  });
  it("Sales: the send never asks for one press", async () => {
    const a = acts();
    await act(async () => void show(a, false));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: /DEMO Maroon Kanchi pattu/ })));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send to the outbox" })));
    expect(a.send.send).toHaveBeenCalledWith(expect.not.objectContaining({ sendNow: true }));
  });
  it("an empty catalogue says so; a failed read says why; More reads the next page", async () => {
    const empty = acts({ open: vi.fn(async () => ({ ok: true as const, words: WORDS, items: [], next: null })) });
    await act(async () => void show(empty));
    expect(screen.getByText("Nothing in your catalogue has a photo yet.")).toBeInTheDocument();
    cleanup();
    await act(async () => void show(acts({ open: vi.fn(async () => ({ ok: false as const, error: "Something went wrong." })) })));
    expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong.");
    cleanup();
    const paged = acts({ open: vi.fn(async (after: string | null) => ({ ok: true as const, words: WORDS, items: after ? [{ ...ITEMS[0], id: "c27a36f2-ef14-4f33-b10f-3e03bade04bb", name: "Second" }] : ITEMS, next: after ? null : "c1" })) });
    await act(async () => void show(paged));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Show more" })));
    expect(paged.open).toHaveBeenLastCalledWith("c1");
    expect(screen.getByRole("button", { name: /Second/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });
});
