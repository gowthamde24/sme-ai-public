import { within, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
vi.mock("./queue/LazyQueueComposer", async () => ({ QueueComposer: (await import("./queue/QueueComposer")).QueueComposer }));

import { wordsFor } from "@/i18n/app-words";
import { parseThread } from "@/lib/api/whatsapp";
import { forgetPicked } from "@/lib/chats/picked-store";
import { forgetTyped } from "@/lib/chats/typed-store";

import { Conversation, type ConversationProps } from "./Conversation";

/** Photos and own words in a chat (planner, 28 Dec 2026, points 6 and 7): up to 12 items from what the shop sells go as messages of four, the first with the typed words, each with its own id so a retry sends only the rest; a person's own message that waits is never called the assistant's reply. */
const W = wordsFor("en", ["chats6.", "wa.", "nc.", "outbox.reason.", "outbox.flag.", "apierr.", "dst.teach", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "ld.source."], ["pl.gst.link", "dta.btn.working", "palette.close"]);
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
const L1 = "510a4421-aaaa-4aaa-8aaa-000000000001";
const M = (n: number) => `bbbbbbbb-bbbb-4bbb-8bbb-00000000000${n}`;
const thread = parseThread({
  lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, channel: "whatsapp", customer_check: "yes",
  items: [
    { direction: "in", id: M(1), at: "2026-11-13T03:00:00Z", text: "Do you have red sarees?" },
    { direction: "out", id: M(2), at: "2026-11-13T03:01:00Z", text: "Yes, red and blue.", status: "sent", by: "owner" },
    { direction: "in", id: M(3), at: "2026-11-13T03:02:00Z", text: "Price of the blue one?" },
  ],
});

const U = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const items = Array.from({ length: 6 }, (_, i) => ({ id: U(i + 1), name: `Item ${i + 1}`, thumb: null, price: null }));
const ok = { ok: true as const, data: { status: "queued", reason: "" } };
const acts = (over: Record<string, unknown> = {}) =>
  ({ reply: vi.fn(async () => ok), replyState: vi.fn(async () => ({ ok: true as const, data: "none" as const })), sendTemplate: vi.fn(), markRead: vi.fn(async () => ({ ok: true as const, data: null })), approve: vi.fn(), reject: vi.fn(async () => ({ ok: true as const, message: "x" })), edit: vi.fn(), setAssistant: null, photoItems: vi.fn(async () => ({ ok: true as const, data: items })), replyPhotos: vi.fn(async () => ok), ...over }) as unknown as ConversationProps["actions"];
const convo = (actions: ConversationProps["actions"], over: Partial<ConversationProps> = {}) => <Conversation words={W} userId="u1" leadId={L1} name="Ravi Kumar" thread={thread} waiting={null} canDecide canReply assistantOn switchState="free" teach={null} actions={actions} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source="WhatsApp" now={Date.parse("2026-11-13T06:00:00Z")} queued={null} {...over} />;
beforeEach(() => window.localStorage.clear());
afterEach(() => {
  cleanup();
  forgetTyped();
  forgetPicked();
});

async function pickAll() {
  fireEvent.click(await screen.findByRole("button", { name: "Add photos" }));
  for (const b of await screen.findAllByRole("checkbox")) fireEvent.click(b);
}

describe("the Add photos panel (owner, 31 Dec 2026: 'I clicked Add photos, what is done here')", () => {
  const open = async () => fireEvent.click(await screen.findByRole("button", { name: "Add photos" }));
  it("opening it shows the items AT ONCE: one source, no second click, no 'From what you sell' button", async () => {
    const a = acts();
    render(convo(a));
    await open();
    expect(await screen.findAllByRole("checkbox")).toHaveLength(6);
    expect(a.photoItems).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: "From what you sell" })).toBeNull();
  });
  it("the closing button says Close while nothing is picked, then Add 1 photo, Add 2 photos; the picked items stay above the box", async () => {
    render(convo(acts()));
    await open();
    const panel = () => document.querySelector('[data-part="add-photos-panel"]') as HTMLElement;
    expect(within(panel()).getByRole("button", { name: "Close" })).toBeInTheDocument();
    const boxes = await screen.findAllByRole("checkbox");
    fireEvent.click(boxes[0]);
    expect(within(panel()).getByRole("button", { name: "Add 1 photo" })).toBeInTheDocument();
    fireEvent.click(boxes[1]);
    fireEvent.click(within(panel()).getByRole("button", { name: "Add 2 photos" }));
    expect(document.querySelector('[data-part="add-photos-panel"]')).toBeNull();
    expect(document.querySelectorAll('[data-part="photos-picked"] li')).toHaveLength(2);
  });
  it("no item with a photo: says so plainly, with a real button to What you sell", async () => {
    render(convo(acts({ photoItems: vi.fn(async () => ({ ok: true as const, data: [] })) })));
    await open();
    expect(await screen.findByText(/None of your items has a photo yet/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Open What you sell" });
    expect(link.getAttribute("href")).toMatch(/\/what-you-sell$/);
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
  });
  it("a person who may not open What you sell gets the sentence without the button", async () => {
    render(convo(acts({ photoItems: vi.fn(async () => ({ ok: true as const, data: [] })) }), { canDecide: false, canReply: true }));
    await open();
    expect(await screen.findByText(/None of your items has a photo yet/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open What you sell" })).toBeNull();
  });
});

describe("Add photos in a chat", () => {
  it("six items go as two messages: the first with the typed words and four photos, the second with two", async () => {
    const a = acts();
    render(convo(a));
    fireEvent.change(document.querySelector("textarea") as HTMLTextAreaElement, { target: { value: "Here are some" } });
    await pickAll();
    fireEvent.click(document.querySelector('[data-part="composer-send"]') as HTMLElement);
    const send = a.replyPhotos as unknown as ReturnType<typeof vi.fn>;
    await waitFor(() => expect(send).toHaveBeenCalledTimes(2));
    const [one, two] = send.mock.calls;
    expect(one[1]).toBe("Here are some");
    expect(one[3]).toHaveLength(4);
    expect(two[1]).toBe("");
    expect(two[3]).toHaveLength(2);
    expect(one[0]).not.toBe(two[0]);
  });
  it("a failure on the second message keeps those items; the second press sends only them, never the first four again", async () => {
    const replyPhotos = vi.fn().mockResolvedValueOnce(ok).mockResolvedValueOnce({ ok: true, data: { status: "failed", reason: "" } }).mockResolvedValueOnce(ok);
    render(convo(acts({ replyPhotos })));
    await pickAll();
    fireEvent.click(document.querySelector('[data-part="composer-send"]') as HTMLElement);
    await waitFor(() => expect(replyPhotos).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(document.querySelector('[data-part="composer-send"]')).toBeEnabled());
    fireEvent.click(document.querySelector('[data-part="composer-send"]') as HTMLElement);
    await waitFor(() => expect(replyPhotos).toHaveBeenCalledTimes(3));
    expect(replyPhotos.mock.calls[2][3]).toHaveLength(2);
    expect(replyPhotos.mock.calls[2][3]).toEqual(replyPhotos.mock.calls[1][3]);
  });
  it("is not offered to a person who may not write", () => {
    render(convo(acts({ photoItems: null, replyPhotos: null })));
    expect(screen.queryByRole("button", { name: "Add photos" })).toBeNull();
  });
});

describe("a person's own message that waits", () => {
  const waiting = { id: U(77), source: "owner", text: "It costs Rs 4,500", language: "en", media: [], reasons: [] };
  it("says it is theirs, never the assistant's reply, and has no 'Write my own'", () => {
    render(convo(acts(), { waiting }));
    expect(screen.getByText("YOUR MESSAGE · WAITING FOR YOUR OK")).toBeInTheDocument();
    expect(screen.queryByText("REPLY READY · WAITING FOR YOUR OK")).toBeNull();
    expect(screen.queryByRole("button", { name: "Write my own" })).toBeNull();
    expect(screen.getByRole("button", { name: "Send" })).toBeInTheDocument();
  });
  it("the assistant's draft keeps its own label and 'Write my own'", () => {
    render(convo(acts(), { waiting: { ...waiting, source: "assistant" } }));
    expect(screen.getByText("REPLY READY · WAITING FOR YOUR OK")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Write my own" })).toBeInTheDocument();
  });
});

describe("a held price reply that only lacks the GST answer (C1 #1854)", () => {
  const waiting = { id: U(78), reason: "gst_not_said", source: "assistant", text: "The price is 4,500.", language: "en", media: [], reasons: ["Only one answer is missing: whether your prices include GST."] };
  it("leads the Owner to the shop's one GST question with a real button", () => {
    render(convo(acts(), { waiting, gstScreens: true }));
    const link = screen.getByRole("link", { name: "Answer the GST question" });
    expect(link).toHaveAttribute("href", `${BASE}/price-list#gst`);
    expect(link.className).not.toMatch(/underline/);
  });
  it("is NOT drawn while the price page is switched off (PRICE_SAVE_SCREENS): there is nowhere for it to lead", () => {
    render(convo(acts(), { waiting }));
    expect(screen.queryByRole("link", { name: "Answer the GST question" })).toBeNull();
  });
  it("is not drawn for another reason, or for someone who may not decide", () => {
    render(convo(acts(), { waiting: { ...waiting, reason: "two_prices" }, gstScreens: true }));
    expect(screen.queryByRole("link", { name: "Answer the GST question" })).toBeNull();
    cleanup();
    render(convo(acts(), { waiting, canDecide: false, canJudge: true, gstScreens: true }));
    expect(screen.queryByRole("link", { name: "Answer the GST question" })).toBeNull();
  });
});

describe("the chosen photos survive the chat being drawn anew (Don't send, a changed waiting reply; review of 1 Jan 2027)", () => {
  it("photos picked for the person's own reply are still there after the waiting reply is declined and the chat comes back without it", async () => {
    const a = acts();
    const waiting = { id: U(77), source: "assistant", text: "It costs Rs 4,500", language: "en", media: [], reasons: [] };
    const first = render(convo(a, { waiting }));
    fireEvent.click(await screen.findByRole("button", { name: "Add photos" }));
    const boxes = await screen.findAllByRole("checkbox");
    fireEvent.click(boxes[0]);
    fireEvent.click(boxes[1]);
    expect(document.querySelectorAll('[data-part="photos-picked"] li')).toHaveLength(2);
    first.unmount(); // what the page does: a new key, the chat drawn again (its waiting reply is gone)
    render(convo(a, { waiting: null }));
    expect(document.querySelectorAll('[data-part="photos-picked"] li')).toHaveLength(2);
  });
  it("another person (or another chat) starts with none, and signing out empties them", async () => {
    const a = acts();
    const one = render(convo(a));
    fireEvent.click(await screen.findByRole("button", { name: "Add photos" }));
    fireEvent.click((await screen.findAllByRole("checkbox"))[0]);
    one.unmount();
    window.dispatchEvent(new Event("sme:left"));
    render(convo(a));
    expect(document.querySelectorAll('[data-part="photos-picked"] li')).toHaveLength(0);
  });
});
