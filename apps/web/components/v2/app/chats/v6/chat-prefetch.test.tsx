import { cleanup, fireEvent, render } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

// every <Link> reports what its `prefetch` prop is: false = never asked for, null = asked for (Next's default behaviour)
vi.mock("next/link", () => ({
  default: ({ prefetch, children, ...rest }: { prefetch?: unknown; children?: React.ReactNode } & Record<string, unknown>) => (
    <a data-prefetch={String(prefetch)} {...(rest as object)}>
      {children}
    </a>
  ),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));

import { wordsFor } from "@/i18n/app-words";
import { parseConversationPage } from "@/lib/api/whatsapp";

import { ChatList } from "./ChatList";

const W = wordsFor("en", ["chats6.", "wa."]);
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
const lead = (n: number) => `aaaaaaaa-aaaa-4aaa-8aaa-00000000000${n}`;
const conv = (n: number) => ({ lead_id: lead(n), name: `Customer ${n}`, company: null, last_at: "2026-11-13T04:00:00Z", last_direction: "in", preview: "Hello", window_open: true, window_expires_at: null, unread: false, stopped: false, handled_by: "none", channel: "whatsapp" });
const CHATS = parseConversationPage({ conversations: [1, 2, 3, 4].map(conv), next_before: "2026-11-13T03:00:00Z" }).conversations;
const NOW = Date.parse("2026-11-13T06:00:00Z");
const list = () => <ChatList words={W} base={BASE} filter="all" q="" chats={CHATS} waiting={new Set()} selectedId={null} now={NOW} olderHref={`${BASE}/chats?before=x`} />;
const states = (root: HTMLElement) => [...root.querySelectorAll("a[href]")].map((a) => a.getAttribute("data-prefetch"));

afterEach(cleanup);

describe("the chat list asks for no page by itself (production, 31 Dec 2026: every 20 s refresh of the open chat made ~20 prefetches, each with two Auth calls and a render)", () => {
  it("every row, filter tab and 'older' link is not prefetched when drawn, and a refresh (the same screen drawn again) prefetches nothing", () => {
    const { container, rerender } = render(list());
    expect(container.querySelectorAll("a[href]").length).toBeGreaterThan(6);
    expect(states(container).every((s) => s === "false")).toBe(true);
    rerender(list()); // what a router.refresh() does: the screen again, with the same words
    expect(states(container).every((s) => s === "false")).toBe(true);
  });
  it("a pointer (or a finger) on one row asks for that row's page, and for nothing else", () => {
    const { container } = render(list());
    const rows = [...container.querySelectorAll('[data-part="chat-list"] a[href]')] as HTMLElement[];
    fireEvent.pointerEnter(rows[1]);
    expect(states(container).filter((s) => s === "null")).toHaveLength(1);
    expect(rows[1].getAttribute("data-prefetch")).toBe("null");
  });
});
