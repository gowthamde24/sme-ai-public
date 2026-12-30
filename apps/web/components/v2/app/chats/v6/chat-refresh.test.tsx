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

describe("the open chat reads itself every 20 s while the person is there, every 40 s after ten minutes of nothing (job fast-taps, 1 Jan 2027: a customer's message must not wait)", () => {
  afterEach(() => {
    vi.useRealTimers();
  });
  const sec = (n: number) => n * 1000;
  const min = (n: number) => n * 60_000;
  const touch = (type = "pointerdown") => window.dispatchEvent(new Event(type));

  it("asks every 20 s, however long the chat stays unchanged, while the person touches the page now and then", () => {
    vi.useFakeTimers();
    render(convo(acts()));
    vi.advanceTimersByTime(sec(19));
    expect(nav.refresh).not.toHaveBeenCalled();
    vi.advanceTimersByTime(sec(1));
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    for (let i = 0; i < 6; i++) {
      vi.advanceTimersByTime(min(5)); // 15 reads in five minutes
      touch("keydown");
    }
    expect(nav.refresh).toHaveBeenCalledTimes(1 + 6 * 15);
  });

  it("after ten minutes without a touch the pace is 40 s; the first touch after the pause reads at once and brings 20 s back", () => {
    vi.useFakeTimers();
    render(convo(acts()));
    vi.advanceTimersByTime(min(10) + sec(1)); // 30 reads at 20 s, the last ones just inside the ten minutes
    const before = nav.refresh.mock.calls.length;
    nav.refresh.mockClear();
    vi.advanceTimersByTime(min(4)); // 4 minutes at 40 s
    expect(nav.refresh.mock.calls.length).toBe(6);
    expect(before).toBeGreaterThanOrEqual(29);
    nav.refresh.mockClear();
    touch("pointerdown"); // the first activity after the pause
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(sec(60));
    expect(nav.refresh).toHaveBeenCalledTimes(1 + 3);
  });

  it("a hidden tab asks for nothing, and when it comes back it reads at once (and then at its pace)", () => {
    vi.useFakeTimers();
    const state = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    render(convo(acts()));
    vi.advanceTimersByTime(min(5));
    expect(nav.refresh).not.toHaveBeenCalled();
    state.mockReturnValue("visible");
    document.dispatchEvent(new Event("visibilitychange"));
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(sec(20));
    expect(nav.refresh).toHaveBeenCalledTimes(2);
    state.mockRestore();
  });

  it("coming back to a window that has just read does not read twice, and a closed chat stops asking", () => {
    vi.useFakeTimers();
    const { unmount } = render(convo(acts()));
    vi.advanceTimersByTime(sec(20));
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    window.dispatchEvent(new Event("focus")); // read 0 s ago
    expect(nav.refresh).toHaveBeenCalledTimes(1);
    unmount();
    vi.advanceTimersByTime(min(30));
    expect(nav.refresh).toHaveBeenCalledTimes(1);
  });
});
