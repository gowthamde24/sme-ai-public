import { cleanup, render } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
vi.mock("./queue/LazyQueueComposer", async () => ({ QueueComposer: (await import("./queue/QueueComposer")).QueueComposer }));

import { wordsFor } from "@/i18n/app-words";
import { parseThread } from "@/lib/api/whatsapp";
import { forgetTyped } from "@/lib/chats/typed-store";

import { Conversation } from "./Conversation";

/** The coloured chat (owner, 27 Dec 2026): bubbles, tails, ticks from the real status only, the other-channel tint. */
const W = wordsFor("en", ["chats6.", "wa.", "nc.", "outbox.reason.", "outbox.flag.", "apierr.", "dst.teach", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "ld.source."], ["dta.btn.working", "palette.close"]);
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
const L1 = "510a4421-aaaa-4aaa-8aaa-000000000001";
const M = (n: number) => `bbbbbbbb-bbbb-4bbb-8bbb-00000000000${n}`;
const thread = (channel: string | null = "whatsapp") =>
  parseThread({
    lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, channel,
    items: [
      { direction: "in", id: M(1), at: "2026-11-13T03:00:00Z", text: "Hello" },
      { direction: "in", id: M(2), at: "2026-11-13T03:01:00Z", text: "Do you have red sarees?" },
      { direction: "out", id: M(3), at: "2026-11-13T03:02:00Z", text: "Sent only", status: "sent", by: "owner" },
      { direction: "out", id: M(4), at: "2026-11-13T03:03:00Z", text: "Delivered", status: "sent", delivery: "delivered", by: "assistant" },
      { direction: "out", id: M(5), at: "2026-11-13T03:04:00Z", text: "Read", status: "sent", delivery: "read", by: "owner" },
      { direction: "out", id: M(6), at: "2026-11-13T03:05:00Z", text: "Did not go", status: "failed", delivery: "failed", delivery_error: "other_error", by: "owner" },
      { direction: "out", id: M(7), at: "2026-11-13T03:06:00Z", text: "Waits", status: "queued", reason: "quiet_hours", by: "owner" },
    ],
  });
const acts = () => ({ reply: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })), replyState: vi.fn(async () => ({ ok: true as const, data: "none" as const })), sendTemplate: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })), markRead: vi.fn(async () => ({ ok: true as const, data: null })), approve: vi.fn(async () => ({ ok: true as const, message: "Sent." })), reject: vi.fn(async () => ({ ok: true as const, message: "Not sent." })), edit: vi.fn(async (_i: string, text: string) => ({ ok: true as const, message: "x", text })), setAssistant: vi.fn(async (on: boolean) => ({ ok: true as const, on })) });
const show = (t = thread()) => render(<Conversation words={W} userId="u1" leadId={L1} name="Ravi Kumar" thread={t} waiting={null} canDecide canReply assistantOn switchState="free" teach={null} actions={acts()} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source={null} now={Date.parse("2026-11-13T06:00:00Z")} queued={null} />);
afterEach(() => {
  cleanup();
  forgetTyped();
});

describe("the coloured chat", () => {
  it("the customer's bubbles are white on the left, ours green on the right; only the first of a run has the tail", () => {
    show();
    const lis = [...document.querySelectorAll("li[data-direction]")];
    expect(lis.map((l) => l.getAttribute("data-direction"))).toEqual(["in", "in", "out", "out", "out", "out", "out"]);
    const bubbles = lis.map((l) => l.querySelector(".chat-bubble") as HTMLElement);
    expect(bubbles.slice(0, 2).every((b) => b.classList.contains("chat-in"))).toBe(true);
    expect(bubbles.slice(2).every((b) => b.classList.contains("chat-out"))).toBe(true);
    expect(bubbles.map((b) => b.getAttribute("data-tail"))).toEqual(["yes", null, "yes", null, null, null, null]);
    expect(document.querySelector('[data-part="chat-column"]')).toHaveClass("chat-pane");
    expect(document.querySelector('[data-part="day"]')).toHaveClass("chat-day", "rounded-lg");
  });
  it("ticks come from the real status only: one for sent, two for delivered, two BLUE only for read; none for failed or waiting", () => {
    show();
    const t = (n: number) => document.querySelectorAll("li[data-direction]")[n].querySelector(".chat-tick");
    expect(t(2)?.getAttribute("data-ticks")).toBe("1");
    expect(t(3)?.getAttribute("data-ticks")).toBe("2");
    expect(t(3)?.getAttribute("data-read")).toBeNull();
    expect(t(4)?.getAttribute("data-ticks")).toBe("2");
    expect(t(4)?.getAttribute("data-read")).toBe("yes");
    expect(t(5)).toBeNull();
    expect(t(6)).toBeNull();
  });
  it("a failed message keeps its red state and the reason; a waiting one has a clock; the assistant's is marked", () => {
    show();
    const failed = document.querySelectorAll("li[data-direction]")[5];
    expect(failed.querySelector(".chat-bubble")?.className).toMatch(/outline-red-text/);
    expect(failed.querySelector('[data-part="failed-note"]')?.className).toMatch(/text-red-text/);
    expect(failed).toHaveTextContent("WhatsApp could not deliver it and did not say why.");
    const waits = document.querySelectorAll("li[data-direction]")[6];
    expect(waits.querySelector("svg")).not.toBeNull();
    expect(document.querySelectorAll("li[data-direction]")[3].querySelector(".chat-assist")).not.toBeNull();
  });
  it("a chat that is not from WhatsApp is marked for the other tint; WhatsApp and an unknown channel get the green one", () => {
    show(thread("instagram"));
    expect(document.querySelector('[data-chat="conversation"]')).toHaveAttribute("data-channel", "other");
    cleanup();
    show(thread("whatsapp"));
    expect(document.querySelector('[data-chat="conversation"]')).toHaveAttribute("data-channel", "whatsapp");
    cleanup();
    show(thread(null));
    expect(document.querySelector('[data-chat="conversation"]')).toHaveAttribute("data-channel", "whatsapp");
  });
});
