import { cleanup, render, screen } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
vi.mock("./queue/LazyQueueComposer", async () => ({ QueueComposer: (await import("./queue/QueueComposer")).QueueComposer }));

import { wordsFor } from "@/i18n/app-words";
import { parseThread } from "@/lib/api/whatsapp";
import { forgetTyped } from "@/lib/chats/typed-store";

import { Conversation } from "./Conversation";

/** The chat with the 24 hours CLOSED (the queue box is shown) and "Is this a customer?" answered: the live page drew the button again at every refresh because two siblings shared one key (planner, 26 Dec 2026). */
const W = wordsFor("en", ["chats6.", "wa.", "nc.", "outbox.reason.", "outbox.flag.", "apierr.", "dst.teach", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "ld.source."], ["dta.btn.working", "palette.close"]);
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
const L1 = "510a4421-aaaa-4aaa-8aaa-000000000001";
const thread = () => parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: false, window_expires_at: null, next_before: null, customer_check: "yes", items: [{ direction: "in", id: "bbbbbbbb-bbbb-4bbb-8bbb-000000000002", at: "2026-11-13T03:00:00Z", text: "Do you have red sarees?" }] });
const ok = async () => ({ ok: true as const });
const acts = () => ({ reply: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })), replyState: vi.fn(async () => ({ ok: true as const, data: "none" as const })), sendTemplate: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })), markRead: vi.fn(async () => ({ ok: true as const, data: null })), approve: vi.fn(async () => ({ ok: true as const, message: "Sent." })), reject: vi.fn(async () => ({ ok: true as const, message: "Not sent." })), edit: vi.fn(async (_i: string, text: string) => ({ ok: true as const, message: "x", text })), setAssistant: vi.fn(async (on: boolean) => ({ ok: true as const, on })) });
const queue = { queue: vi.fn(async () => ({ ok: false as const, refusal: "unknown" as never })), cancel: vi.fn(), poll: vi.fn(async () => ({ ok: true as const, data: null })) };
const customer = { yes: vi.fn(ok), check: vi.fn(async () => ({ ok: true as const, data: { canPress: true, refused: null, visits: [], otherContacts: 0 } })), mark: null };
const convo = (i: number) => <Conversation words={W} userId="u1" leadId={L1} name="Ravi Kumar" thread={thread()} waiting={null} canDecide canReply assistantOn switchState="free" teach={null} actions={acts()} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source={null} now={Date.parse("2026-11-13T06:00:00Z") + i * 20_000} queued={null} queue={queue as never} customer={{ ...customer }} />;

afterEach(() => {
  document.querySelectorAll('[data-part="profile-check-slot"]').forEach((e) => e.remove());
  cleanup();
  forgetTyped();
  vi.restoreAllMocks();
});

describe("the chat with the 24 hours closed, refreshed again and again", () => {
  it("React never says two children have the same key, and exactly ONE 'Not a customer' button stays, in the same place", () => {
    const err = vi.spyOn(console, "error").mockImplementation(() => {});
    const slot = document.createElement("div");
    slot.setAttribute("data-part", "profile-check-slot");
    document.body.appendChild(slot);
    const { rerender } = render(convo(0));
    expect(document.querySelector('[data-part="composer"][data-view]')).not.toBeNull(); // the queue box is there
    const btn = screen.getByRole("button", { name: "Not a customer" });
    for (let i = 1; i <= 8; i++) {
      rerender(convo(i));
      expect(screen.getAllByRole("button", { name: "Not a customer" })).toHaveLength(1);
    }
    expect(screen.getByRole("button", { name: "Not a customer" })).toBe(btn);
    const keyWarnings = err.mock.calls.filter((c) => /same key|unique "key"/i.test(String(c[0]) + String(c[1] ?? "")));
    expect(keyWarnings).toEqual([]);
    expect(err.mock.calls.map((c) => String(c[0]).slice(0, 120))).toEqual([]);
  });
});
