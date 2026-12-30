import { cleanup, render } from "@testing-library/react";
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

/** (fixtures copied from chat-photos.test.tsx) Photos and own words in a chat (planner, 28 Dec 2026, points 6 and 7): up to 12 items from what the shop sells go as messages of four, the first with the typed words, each with its own id so a retry sends only the rest; a person's own message that waits is never called the assistant's reply. */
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

beforeEach(() => {
  nav.refresh.mockReset();
  window.localStorage.clear();
});
afterEach(() => {
  cleanup();
  forgetTyped();
  forgetPicked();
});

describe("the open chat reads itself less and less often while nothing changes (job fast-taps, 31 Dec 2026)", () => {
  afterEach(() => {
    vi.useRealTimers();
  });
  const sec = (n: number) => n * 1000;

  it("asks at 20 s, then 40 s, 80 s and 120 s later while the chat does not change", async () => {
    vi.useFakeTimers();
    render(convo(acts()));
    expect(nav.refresh).not.toHaveBeenCalled();
    vi.advanceTimersByTime(sec(19));
    expect(nav.refresh).not.toHaveBeenCalled();
    vi.advanceTimersByTime(sec(1)); // t = 20
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(sec(39)); // t = 59
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(sec(1)); // t = 60
    expect(nav.refresh).toHaveBeenCalledTimes(2);
    vi.advanceTimersByTime(sec(80)); // t = 140
    expect(nav.refresh).toHaveBeenCalledTimes(3);
    vi.advanceTimersByTime(sec(120) * 3); // the pace stops growing at 120 s
    expect(nav.refresh).toHaveBeenCalledTimes(6);
  });

  it("a message arriving, or the tick of one changing, brings the 20 s pace back", () => {
    vi.useFakeTimers();
    const { rerender } = render(convo(acts()));
    vi.advanceTimersByTime(sec(20)); // 1st
    vi.advanceTimersByTime(sec(40)); // 2nd (the chat did not change)
    expect(nav.refresh).toHaveBeenCalledTimes(2);
    // a new message comes in with the page's refresh
    const more = parseThread({ ...JSON.parse(JSON.stringify(thread)), lead_id: L1, items: [...thread.items.map((m) => ({ ...m })), { direction: "in", id: M(4), at: "2026-11-13T03:05:00Z", text: "Hello?" }] });
    rerender(convo(acts(), { thread: more }));
    vi.advanceTimersByTime(sec(80)); // the 3rd was due 80 s after the 2nd: it sees the change
    expect(nav.refresh).toHaveBeenCalledTimes(3);
    vi.advanceTimersByTime(sec(20)); // and the next one is at the base pace again
    expect(nav.refresh).toHaveBeenCalledTimes(4);
  });

  it("does not ask while the tab is behind another, and stops when the chat is closed", () => {
    vi.useFakeTimers();
    const hidden = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    const { unmount } = render(convo(acts()));
    vi.advanceTimersByTime(sec(300));
    expect(nav.refresh).not.toHaveBeenCalled();
    hidden.mockReturnValue("visible");
    vi.advanceTimersByTime(sec(120));
    expect(nav.refresh).toHaveBeenCalled();
    const n = nav.refresh.mock.calls.length;
    unmount();
    vi.advanceTimersByTime(sec(600));
    expect(nav.refresh).toHaveBeenCalledTimes(n);
    hidden.mockRestore();
  });
});
