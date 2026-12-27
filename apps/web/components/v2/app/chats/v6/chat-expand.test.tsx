import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
vi.mock("./queue/LazyQueueComposer", async () => ({ QueueComposer: (await import("./queue/QueueComposer")).QueueComposer }));

import { wordsFor } from "@/i18n/app-words";
import { parseThread } from "@/lib/api/whatsapp";
import { forgetTyped } from "@/lib/chats/typed-store";

import { ChatGrid } from "./ChatLayout";
import { Conversation } from "./Conversation";
import { ProfilePhotos } from "./ProfileExtras";

/** The wide, expandable chat (owner, 27 Dec 2026): the profile closed by default, a button that hides the list (remembered, Esc brings it back), a click on the name opens the profile, a search inside the chat. */
const W = wordsFor("en", ["chats6.", "wa.", "nc.", "outbox.reason.", "outbox.flag.", "apierr.", "dst.teach", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "ld.source."], ["dta.btn.working", "palette.close"]);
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
const acts = () => ({ reply: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })), replyState: vi.fn(async () => ({ ok: true as const, data: "none" as const })), sendTemplate: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })), markRead: vi.fn(async () => ({ ok: true as const, data: null })), approve: vi.fn(async () => ({ ok: true as const, message: "Sent." })), reject: vi.fn(async () => ({ ok: true as const, message: "Not sent." })), edit: vi.fn(async (_i: string, text: string) => ({ ok: true as const, message: "x", text })), setAssistant: vi.fn(async (on: boolean) => ({ ok: true as const, on })) });
const page = () => (
  <ChatGrid
    listHidden={false}
    conversationHidden={false}
    profileOnPhone={false}
    closeLabel="Close profile"
    list={<p>the list</p>}
    conversation={<Conversation words={W} userId="u1" leadId={L1} name="Ravi Kumar" thread={thread} waiting={null} canDecide canReply assistantOn switchState="free" teach={null} actions={acts()} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source="WhatsApp" now={Date.parse("2026-11-13T06:00:00Z")} queued={null} />}
    profile={<aside data-part="the-profile">profile</aside>}
  />
);
beforeEach(() => window.localStorage.clear());
afterEach(() => {
  cleanup();
  forgetTyped();
});

describe("the expandable chat", () => {
  it("opens with the profile closed and the list shown; a click on the name opens the profile and again closes it", () => {
    render(page());
    const grid = document.querySelector('[data-part="chat-grid"]') as HTMLElement;
    expect(grid.getAttribute("data-profile")).toBeNull();
    expect(grid.className).toContain("lg:grid-cols-[330px_minmax(0,1fr)]");
    fireEvent.click(document.querySelector('[data-part="chat-profile-open"]') as HTMLElement);
    expect(grid.getAttribute("data-profile")).toBe("yes");
    expect(grid.className).toContain("min-[1500px]:grid-cols-[330px_minmax(0,1fr)_320px]"); // wide: list + chat + profile
    expect(grid.className).toContain("lg:grid-cols-[minmax(0,1fr)_320px]"); // narrower: the profile takes the list's place
    expect(document.querySelector('[data-part="chat-grid"] > div')?.className).toContain("lg:max-[1499px]:hidden");
    fireEvent.click(document.querySelector('[data-part="profile-close"]') as HTMLElement);
    expect(grid.getAttribute("data-profile")).toBeNull();
  });
  it("the expand button hides the list, is remembered in this browser, and Esc brings the list back", () => {
    const { unmount } = render(page());
    const grid = document.querySelector('[data-part="chat-grid"]') as HTMLElement;
    fireEvent.click(document.querySelector('[data-part="chat-expand"]') as HTMLElement);
    expect(grid.getAttribute("data-expanded")).toBe("yes");
    expect(grid.className).toContain("lg:grid-cols-[minmax(0,1fr)]");
    expect(window.localStorage.getItem("sme.chats.expanded")).toBe("1");
    unmount();
    render(page()); // a new visit: still expanded
    const again = document.querySelector('[data-part="chat-grid"]') as HTMLElement;
    expect(again.getAttribute("data-expanded")).toBe("yes");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(again.getAttribute("data-expanded")).toBeNull();
    expect(window.localStorage.getItem("sme.chats.expanded")).toBe("0");
  });
  it("search in the chat: the hits are marked, the count says where it is, Next jumps, nothing found says so", () => {
    Element.prototype.scrollIntoView = vi.fn();
    render(page());
    fireEvent.click(document.querySelector('[data-part="chat-search-open"]') as HTMLElement);
    const box = screen.getByRole("searchbox", { name: "Search in this chat" });
    fireEvent.change(box, { target: { value: "blue" } });
    expect(document.querySelectorAll("li[data-hit]")).toHaveLength(2);
    expect(document.querySelector('[data-part="chat-search-count"]')).toHaveTextContent("1 of 2");
    expect(document.querySelectorAll('li[data-hit="current"]')).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Next hit" }));
    expect(document.querySelector('[data-part="chat-search-count"]')).toHaveTextContent("2 of 2");
    fireEvent.change(box, { target: { value: "zebra" } });
    expect(document.querySelector('[data-part="chat-search-count"]')).toHaveTextContent("Nothing found");
    expect(document.querySelectorAll("li[data-hit]")).toHaveLength(0);
  });
});

describe("the profile's photos", () => {
  const words = { open: "Photos you sent", of: "Photo {n} of {total}", prev: "Previous", next: "Next", close: "Close", empty: "You have not sent photos in this chat yet." };
  const photos = [1, 2, 3].map((n) => ({ id: `p${n}`, thumb: `https://img.example.test/t${n}.jpg`, large: `https://img.example.test/l${n}.jpg`, at: "2026-11-13T03:00:00Z", from: "out" as const }));
  it("says so in one line when there are none", () => {
    render(<ProfilePhotos photos={[]} words={words} />);
    expect(screen.getByText("You have not sent photos in this chat yet.")).toBeInTheDocument();
  });
  it("a tap opens the large picture with Previous and Next (arrow keys too) and Esc closes it", () => {
    render(<ProfilePhotos photos={photos} words={words} />);
    fireEvent.click(screen.getByRole("button", { name: "Photo 2 of 3" }));
    const dlg = screen.getByRole("dialog");
    expect(dlg.querySelector("img")?.getAttribute("src")).toBe("https://img.example.test/l2.jpg");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(dlg.querySelector("img")?.getAttribute("src")).toBe("https://img.example.test/l3.jpg");
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    act(() => void fireEvent.keyDown(window, { key: "ArrowLeft" }));
    expect(dlg.querySelector("img")?.getAttribute("src")).toBe("https://img.example.test/l2.jpg");
    act(() => void fireEvent.keyDown(window, { key: "Escape" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
