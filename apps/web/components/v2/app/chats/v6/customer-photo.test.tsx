import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
vi.mock("./queue/LazyQueueComposer", async () => ({ QueueComposer: (await import("./queue/QueueComposer")).QueueComposer }));

import { LANGS } from "@/i18n/lang";
import { wordsFor } from "@/i18n/app-words";
import { parseThread } from "@/lib/api/whatsapp";

import { Conversation, type ConversationProps } from "./Conversation";

/** The photos a customer sends, in the chat (owner, 29 Dec 2026): small in the bubble, large on a tap; while it is on its way, past its 90 days, or when it could not be fetched, the chat says so. */
const words = (lang: (typeof LANGS)[number]) => wordsFor(lang, ["chats6.", "wa.", "nc.", "outbox.reason.", "outbox.flag.", "apierr.", "dst.teach", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "ld.source."], ["pl.gst.link", "dta.btn.working", "palette.close"]);
const W = words("en");
const L1 = "510a4421-aaaa-4aaa-8aaa-000000000001";
const ID = "bbbbbbbb-bbbb-4bbb-8bbb-000000000001";
const link = (n: number, small = false) => `https://files.example.test/p${small ? "_t" : ""}.jpg?token=${n}`;
const stored = (n = 1, over: Record<string, unknown> = {}) => ({ state: "stored", thumb_url: link(n, true), url: link(n), width: 1280, height: 960, ...over });
const read = (photo: unknown, text = "[image]", direction = "in") =>
  parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, channel: "whatsapp", customer_check: "yes", items: [{ direction, id: ID, at: "2026-12-29T03:00:00Z", text, ...(photo === undefined ? {} : { customer_photo: photo }) }] });
const actions = { reply: vi.fn(), replyState: vi.fn(), sendTemplate: vi.fn(), markRead: vi.fn(async () => ({ ok: true as const, data: null })), approve: vi.fn(), reject: vi.fn(), edit: vi.fn(), setAssistant: null, photoItems: null, replyPhotos: null } as unknown as ConversationProps["actions"];
const convo = (photo: unknown, text?: string, w = W) => <Conversation words={w} userId="u1" leadId={L1} name="Ravi Kumar" thread={read(photo, text)} waiting={null} canDecide canReply assistantOn switchState="free" teach={null} actions={actions} backHref="/a" cardHref="/b" customerHref="/c" source="WhatsApp" now={Date.parse("2026-12-29T06:00:00Z")} queued={null} />;
const bubble = () => document.querySelector(`[data-msg="${ID}"]`) as HTMLElement;
afterEach(cleanup);

/** The proportions a picture's box is given (on an element of its own inside the box). */
const ratioOf = (box: HTMLElement): string => (box.querySelector("span[aria-hidden]") as HTMLElement).style.aspectRatio.split("/")[0]!;

describe("a photo the customer sent", () => {
  it("is a small picture in its own proportions, with words for a screen reader, and no 'cannot be shown' line", () => {
    render(convo(stored()));
    const button = within(bubble()).getByRole("button", { name: "Photo from the customer" });
    expect(within(button).getByRole("img")).toHaveAttribute("src", link(1, true));
    expect(Number(ratioOf(button))).toBeCloseTo(4 / 3, 2);
    expect(button.className).not.toMatch(/underline/);
    expect(bubble().textContent).not.toMatch(/\[image\]|Photo received/);
  });
  it("opens large on a tap and closes again", () => {
    render(convo(stored()));
    fireEvent.click(within(bubble()).getByRole("button"));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("img", { name: "Photo from the customer" })).toHaveAttribute("src", link(1));
    fireEvent.click(within(dialog).getByRole("button", { name: W["palette.close"] }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("keeps its caption under it", () => {
    render(convo(stored(), "Do you have this in blue?"));
    expect(within(bubble()).getByText("Do you have this in blue?")).toBeInTheDocument();
    expect(within(bubble()).getByRole("img")).toBeInTheDocument();
  });
  it("a very long photo is cut in the bubble, not in the large view", () => {
    render(convo(stored(1, { width: 300, height: 1200 })));
    const button = within(bubble()).getByRole("button");
    expect(Number(ratioOf(button))).toBeCloseTo(0.6);
    fireEvent.click(button);
    expect(Number(ratioOf(within(screen.getByRole("dialog")).getByRole("img").parentElement as HTMLElement))).toBeCloseTo(0.25);
  });
  it("a loaded picture is not downloaded again when the chat is read again; one that fails twice says so", () => {
    const { rerender } = render(convo(stored(1)));
    const img = () => within(bubble()).getByRole("img");
    fireEvent.load(img());
    rerender(convo(stored(2)));
    expect(img()).toHaveAttribute("src", link(1, true));
    fireEvent.error(img());
    expect(img()).toHaveAttribute("src", link(2, true));
    fireEvent.error(img());
    expect(within(bubble()).queryByRole("img")).toBeNull();
    expect(bubble()).toHaveTextContent(W["catalogue.photo.error"]);
  });
  it("on its way, and past its 90 days, it says so, also next to a caption", () => {
    render(convo({ state: "waiting" }));
    expect(within(bubble()).getByRole("status")).toHaveTextContent("Photo received. It will show here in a moment.");
    expect(bubble()).not.toHaveTextContent("cannot be shown");
    cleanup();
    render(convo({ state: "expired" }, "this one"));
    expect(bubble()).toHaveTextContent("This photo is no longer here. Photos from customers are kept for 90 days.");
    expect(bubble()).toHaveTextContent("this one");
  });
  it("that could not be fetched, or from an API without photos, keeps the line of before", () => {
    for (const photo of [{ state: "gone" }, undefined]) {
      render(convo(photo));
      expect(bubble()).toHaveTextContent(W["chats6.photo.in"]);
      cleanup();
    }
  });
  it.each(LANGS)("has its words in %s", (lang) => {
    const w = words(lang);
    for (const key of ["waiting", "expired", "alt"]) {
      expect(w[`chats6.photo.${key}`]).toBeTruthy();
      if (lang !== "en") expect(w[`chats6.photo.${key}`]).not.toBe(W[`chats6.photo.${key}`]);
    }
  });
});

describe("reading the answer", () => {
  it("takes only https links and real sizes; anything else is no photo, never a broken chat", () => {
    for (const bad of [null, 5, "x", {}, { state: "new" }, stored(1, { url: "javascript:alert(1)" }), stored(1, { thumb_url: "http://x.test/a.jpg" }), stored(1, { width: 0 }), stored(1, { height: "960" }), stored(1, { url: null })])
      expect(read(bad).items[0].customerPhoto).toBeUndefined();
    expect(read(stored()).items[0].customerPhoto).toMatchObject({ state: "stored", width: 1280 });
  });
  it("is never read on a message of ours", () => {
    expect(read(stored(), "x", "out").items[0].customerPhoto).toBeUndefined();
  });
});
