import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("@/app/login/actions", () => ({ signIn: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
vi.mock("./Lazy", async () => ({ Conversation: (await import("./Conversation")).Conversation, QuoteOutcome: (await import("@/components/v2/app/ds/QuoteOutcome")).QuoteOutcome }));

import { wordsFor } from "@/i18n/app-words";
import { parseCustomerHead, parseTimeline } from "@/lib/api/customer-timeline";
import { parseConversationPage, parseThread } from "@/lib/api/whatsapp";

import { ChatList } from "./ChatList";
import { ChatsV6 } from "./ChatsV6";
import { Conversation, type ConversationProps } from "./Conversation";
import { CustomerCard } from "./CustomerCard";
import { LoginForm } from "@/app/login/login-form";
import { forgetPicked } from "@/lib/chats/picked-store";
import { forgetTyped, readTyped, typedKey } from "@/lib/chats/typed-store";

/** Design system v6: the Chats page (the list with who handled each chat, the conversation with its glowing reply, the customer card). */
const W = wordsFor("en", ["chats6.", "wa.", "outbox.reason.", "outbox.flag.", "apierr.", "dst.teach", "calls6.quote.", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "outcome.cat.", "ld.source."], ["dta.btn.working", "palette.close"]);
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
const L1 = "aaaaaaaa-aaaa-4aaa-8aaa-000000000001";
const L2 = "aaaaaaaa-aaaa-4aaa-8aaa-000000000002";
const L3 = "aaaaaaaa-aaaa-4aaa-8aaa-000000000003";
const L4 = "aaaaaaaa-aaaa-4aaa-8aaa-000000000004";
const M = (n: number) => `bbbbbbbb-bbbb-4bbb-8bbb-00000000000${n}`;
const NOW = Date.parse("2026-11-13T06:00:00Z");
const conv = (lead: string, over: Record<string, unknown> = {}) => ({ lead_id: lead, name: "Ravi Kumar", company: null, last_at: "2026-11-13T04:00:00Z", last_direction: "in", preview: "Do you have red sarees?", window_open: true, window_expires_at: null, unread: false, stopped: false, ...over });
const CHATS = parseConversationPage({
  conversations: [
    conv(L1, { unread: true }),
    conv(L2, { name: "Asha Rao", last_direction: "out", preview: "Thank you, see you soon.", handled_by: "assistant", last_by: "assistant" }),
    conv(L3, { name: "Meena", last_direction: "out", preview: "Visit booked for Saturday", handled_by: "owner", outcome: "visit_booked" }),
    conv(L4, { name: "Sunil", last_direction: "out", preview: "Here is the price list", stopped: true }),
  ],
  next_before: null,
}).conversations;
afterEach(() => {
  cleanup();
  forgetTyped();
  forgetPicked();
  vi.useRealTimers();
  nav.refresh.mockReset();
});

describe("the chat list: our reply that has not gone yet, and deleted messages (owner, 25 Dec 2026)", () => {
  it("'Answered' only for a sent reply: waiting for the morning says so; no reply_state = as before; a deleted message says 'Message deleted'", () => {
    const rows = parseConversationPage({
      conversations: [
        conv(L1, { name: "Asha Rao", last_direction: "out", preview: "Thank you", last_by: "owner", reply_state: "waiting_morning" }),
        conv(L2, { name: "Meena", last_direction: "out", preview: "Sure", last_by: "owner", reply_state: "sent" }),
        conv(L3, { name: "Sunil", last_direction: "out", preview: "Ok", last_by: "owner" }),
        conv(L4, { name: "Ravi", last_direction: "in", preview: "[revoke]" }),
      ],
      next_before: null,
    }).conversations;
    render(<ChatList words={W} base={BASE} filter="all" q="" chats={rows} waiting={new Set()} selectedId={null} now={NOW} olderHref={null} />);
    const said = [...document.querySelectorAll('[data-part="handled-by"]')].map((e) => e.textContent);
    expect(said.slice(0, 3)).toEqual(["Waits for the morning", "Answered", "Answered"]);
    expect(document.body.textContent).toContain("Message deleted");
    expect(document.body.textContent).not.toContain("[revoke]");
  });
});

describe("hold_reason on a chat row (C1, 25 Dec 2026)", () => {
  it("window_closed does not say 'Waits for the morning': it says it needs the owner", () => {
    const rows = parseConversationPage({ conversations: [conv(L1, { name: "Asha Rao", last_direction: "out", preview: "Thank you", last_by: "owner", reply_state: "waiting_morning", hold_reason: "window_closed" })], next_before: null }).conversations;
    render(<ChatList words={W} base={BASE} filter="all" q="" chats={rows} waiting={new Set()} selectedId={null} now={NOW} olderHref={null} />);
    expect(document.querySelector('[data-part="handled-by"]')?.textContent).toBe("Needs you: it will not go by itself");
  });
});

describe("the chat list", () => {
  const list = (over: Partial<React.ComponentProps<typeof ChatList>> = {}) => render(<ChatList words={W} base={BASE} filter="all" q="" chats={CHATS} waiting={new Set([L1])} selectedId={null} now={NOW} olderHref={null} {...over} />);
  it("each row says who handled it: Reply ready for you, Answered by assistant, the outcome, or Done", () => {
    list();
    const label = (l: string) => document.querySelector(`a[href="${BASE}/chats/${l}"] [data-part="handled-by"]`);
    expect(label(L1)).toHaveTextContent("Reply ready for you");
    expect(label(L2)).toHaveTextContent("Answered by assistant");
    expect(label(L3)).toHaveTextContent("Visit booked");
    expect(label(L4)).toHaveTextContent("Done");
    expect(document.querySelector(`a[href="${BASE}/chats/${L4}"]`)).toHaveTextContent("Asked us to stop");
  });
  it("a chat nobody has answered says Needs you", () => {
    list({ waiting: new Set() });
    expect(document.querySelector(`a[href="${BASE}/chats/${L1}"] [data-part="handled-by"]`)).toHaveTextContent("Needs you");
  });
  it("four filters with counts; 'Needs you' holds the waiting reply; the others hold their own", () => {
    list();
    const chips = [...document.querySelectorAll('[data-part="chat-filters"] a')];
    expect(chips.map((a) => a.textContent)).toEqual(["All4", "Needs you1", "By assistant1", "Done2"]);
    expect(chips[1]).toHaveAttribute("href", `${BASE}/chats?filter=needs_you`);
    cleanup();
    list({ filter: "needs_you" });
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    cleanup();
    list({ filter: "done" });
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(document.querySelector('[data-filter="done"]')).toHaveAttribute("aria-current", "true");
  });
  it("the open chat is marked, its link keeps the filter, an unread dot shows, and the number is nowhere", () => {
    list({ selectedId: L2, filter: "assistant" });
    expect(document.querySelector(`a[href="${BASE}/chats/${L2}?filter=assistant"]`)).toHaveAttribute("aria-current", "true");
    cleanup();
    list();
    expect(screen.getByRole("img", { name: "New" })).toBeInTheDocument();
    expect(document.body.innerHTML).not.toMatch(/\+91|wa\.me/);
  });
  it("says so when a filter shows nothing; 'Older' follows the cursor", () => {
    list({ chats: [], olderHref: `${BASE}/chats?before=x` });
    expect(document.querySelector('[data-part="chats-none"]')).toHaveTextContent("No chats here.");
    expect(screen.getByRole("link", { name: "Older chats" })).toHaveAttribute("href", `${BASE}/chats?before=x`);
  });
});

const THREAD = parseThread({
  lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null,
  items: [
    { direction: "out", id: M(3), at: "2026-11-13T03:30:00Z", text: "We have red Kanchi silk from ₹8,000.", status: "sent", delivery: "read", photos: 2, by: "assistant" },
    { direction: "in", id: M(2), at: "2026-11-13T03:00:00Z", text: "Do you have red sarees?" },
    { direction: "out", id: M(1), at: "2026-11-13T02:50:00Z", text: "Namaste! How can we help?", status: "sent", delivery: "delivered", by: "owner", by_you: true },
    { direction: "out", id: M(9), at: "2026-11-13T04:00:00Z", text: "A reply that waits.", status: "needs_approval", reason: "money" },
  ],
});
const decision = (message: string) => ({ ok: true as const, message });
const acts = (over: Partial<ConversationProps["actions"]> = {}): ConversationProps["actions"] => ({
  reply: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })),
  replyState: vi.fn(async () => ({ ok: true as const, data: "none" as const })),
  sendTemplate: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })),
  markRead: vi.fn(async () => ({ ok: true as const, data: null })),
  approve: vi.fn(async () => decision("Sent.")),
  reject: vi.fn(async () => decision("Not sent.")),
  edit: vi.fn(async (_id: string, text: string) => ({ ok: true as const, message: "Words changed.", text })),
  setAssistant: vi.fn(async (on: boolean) => ({ ok: true as const, on })),
  ...over,
});
const teach = () => ({ save: vi.fn(async () => ({ ok: true as const, id: "55555555-5555-4555-8555-555555555555" })), undo: vi.fn(async () => ({ ok: true as const })) });
const WAITING = { id: M(9), text: "Yes, we have red Kanchi silk. Here are three designs.", language: "en", media: [{ position: 1, thumb_url: "https://img.example.test/a.jpg" }, { position: 2, thumb_url: null }], reasons: ["Money", "Promises"] };
const convo = (over: Partial<ConversationProps> = {}) => (
  <Conversation words={W} userId="u1" leadId={L1} name="Ravi Kumar" thread={THREAD} waiting={WAITING} canDecide canReply assistantOn switchState="free" teach={teach()} actions={acts()} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source="Instagram" now={NOW} {...over} />
);

describe("the conversation", () => {
  it("bubbles oldest first; the assistant's are marked 'sent by assistant', the owner's own and the customer's are not", () => {
    render(convo());
    const bubbles = [...document.querySelectorAll("li[data-direction]")];
    expect(bubbles.map((b) => b.getAttribute("data-by"))).toEqual(["owner", "customer", "assistant"]);
    expect(bubbles[0]).toHaveTextContent("Namaste! How can we help?");
    expect(bubbles[2]).toHaveTextContent("sent by assistant");
    expect(bubbles[2]).toHaveTextContent("Photos: 2");
    expect(bubbles[0]).not.toHaveTextContent("sent by assistant");
    expect(bubbles[0]).toHaveTextContent("sent by you");
    expect(bubbles[1]).not.toHaveTextContent("sent by assistant");
    expect(screen.getByRole("heading", { level: 2, name: "Ravi Kumar" })).toBeInTheDocument();
  });
  it("names who sent each message from the API's `by` only: another member, the shop phone, a reminder; missing = no sender and no Teach this (planner, 23 Dec)", () => {
    const at = "2026-11-13T03:30:00Z";
    const thread = parseThread({
      lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null,
      items: [
        { direction: "out", id: M(8), at, text: "No word.", status: "sent", delivery: "read" },
        { direction: "out", id: M(7), at, text: "From the reminders.", status: "sent", delivery: "read", by: "system" },
        { direction: "out", id: M(6), at, text: "From the phone.", status: "sent", delivery: "read", by: "phone" },
        { direction: "out", id: M(5), at, text: "From a colleague.", status: "sent", delivery: "read", by: "owner" },
      ],
    });
    render(convo({ thread, waiting: null }));
    const bubbles = [...document.querySelectorAll("li[data-direction]")];
    const by = (w: string) => bubbles.find((b) => b.getAttribute("data-by") === w) as HTMLElement;
    expect(bubbles.map((b) => b.getAttribute("data-by")).sort()).toEqual(["owner", "phone", "system", "unknown"]);
    expect(by("owner")).toHaveTextContent(/sent from .+/);
    expect(by("owner")).not.toHaveTextContent("sent by you");
    expect(by("phone")).toHaveTextContent("sent from the business phone");
    expect(by("system")).toHaveTextContent("automatic message");
    expect(by("unknown")).not.toHaveTextContent(/sent (by|from)|written by|automatic/);
    for (const b of bubbles) {
      expect(b).not.toHaveTextContent("assistant");
      expect(b.querySelectorAll('[data-part="teach"]').length).toBe(0);
    }
  });
  it("a sent photo shows as its small picture when the API sends it; else the count", () => {
    const thread = parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, items: [{ direction: "out", id: M(4), at: "2026-11-13T03:30:00Z", text: "This one.", status: "sent", delivery: "read", by: "owner", by_you: true, photos: 1, media: [{ position: 0, thumb_url: "https://img.example.test/s.jpg" }] }] });
    render(convo({ thread, waiting: null }));
    const bubble = document.querySelector('li[data-direction="out"]') as HTMLElement;
    expect(bubble.querySelector('[data-part="chat-photos"]')).not.toBeNull();
    expect(bubble).not.toHaveTextContent("Photos: 1");
  });
  it("a message of the assistant that did not go is 'written by assistant', with no tick, never 'sent'", () => {
    const thread = parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, items: [{ direction: "out", id: M(4), at: "2026-11-13T03:30:00Z", text: "Here is your quote.", status: "blocked", reason: "money", by: "assistant" }] });
    render(convo({ thread, waiting: null }));
    const bubble = document.querySelector('li[data-direction="out"]');
    expect(bubble).toHaveTextContent("written by assistant");
    expect(bubble).not.toHaveTextContent("sent by assistant");
    expect(bubble).not.toHaveTextContent("✓");
  });
  it("Teach this is under every ASSISTANT bubble only (source chat), and saves that line", async () => {
    const t = teach();
    render(convo({ teach: t }));
    const bubbles = [...document.querySelectorAll("li[data-direction]")];
    expect(bubbles.map((b) => b.querySelectorAll('[data-part="teach"]').length)).toEqual([0, 0, 1]);
    fireEvent.click(within(bubbles[2] as HTMLElement).getByRole("button", { name: /Teach this/ }));
    fireEvent.change(within(bubbles[2] as HTMLElement).getByRole("textbox"), { target: { value: "Red Kanchi silk starts at ₹7,500." } });
    await act(async () => void fireEvent.click(within(bubbles[2] as HTMLElement).getByRole("button", { name: "Save to Knowledge" })));
    expect(t.save).toHaveBeenCalledWith({ source: "chat", sourceId: M(3), lineIndex: 2, answer: "Red Kanchi silk starts at ₹7,500." });
  });
  it("no Teach this when the person may not teach", () => {
    render(convo({ teach: null }));
    expect(document.querySelectorAll('[data-part="teach"]')).toHaveLength(0);
  });
  it("the waiting reply is a glowing card with its words, photos and the reasons, and is not also a bubble", () => {
    render(convo());
    const card = document.querySelector('[data-part="reply-ready"]') as HTMLElement;
    expect(card).toHaveClass("ds-glow");
    expect(card).toHaveTextContent("REPLY READY · WAITING FOR YOUR OK");
    expect(card).toHaveTextContent("Yes, we have red Kanchi silk. Here are three designs.");
    expect(card.querySelectorAll('[data-part="message-photos"] li')).toHaveLength(2);
    expect(card).toHaveTextContent("Waiting for you because: Money, Promises");
    expect(card).toHaveTextContent("Nothing goes to the customer until you press Send");
    expect(within(card).getAllByRole("button").map((b) => b.textContent)).toEqual(["Send", "Edit", "Write my own", "Don't send"]);
    expect(document.querySelectorAll("li[data-direction]")).toHaveLength(3);
  });
  it("says WhatsApp sending is a sample only on staging, never in production (walkthrough 16 Dec 2026)", () => {
    render(convo());
    const note = document.querySelector('[data-part="ready-note"]') as HTMLElement;
    expect(note).toHaveTextContent(/^Nothing goes to the customer until you press Send\.$/);
    expect(note).not.toHaveTextContent(/staging|sample/i);
    cleanup();
    render(convo({ staging: true }));
    expect(document.querySelector('[data-part="ready-note"]')).toHaveTextContent("Nothing goes to the customer until you press Send. WhatsApp sending is a sample on staging.");
  });
  it("Send is the existing approve; the page is read again; the answer is said", async () => {
    const a = acts();
    render(convo({ actions: a }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send" })));
    expect(a.approve).toHaveBeenCalledWith(M(9));
    expect(screen.getByRole("status")).toHaveTextContent("Sent.");
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("a refused send (no second factor, a stale card) is said in red and nothing is read again", async () => {
    const a = acts({ approve: vi.fn(async () => ({ ok: false as const, error: "Set up your authenticator app first.", mfa: true })) });
    render(convo({ actions: a }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send" })));
    expect(screen.getByRole("alert")).toHaveTextContent("Set up your authenticator app first.");
    expect(nav.refresh).not.toHaveBeenCalled();
  });
  it("Edit changes the words of the waiting message (it stays waiting; nothing is sent)", async () => {
    const a = acts();
    render(convo({ actions: a }));
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Change the words"), { target: { value: "Yes, three designs below." } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save" })));
    expect(a.edit).toHaveBeenCalledWith(M(9), "Yes, three designs below.");
    expect(a.approve).not.toHaveBeenCalled();
    expect(document.querySelector('[data-part="reply-ready"]')).toHaveTextContent("Yes, three designs below.");
    expect(screen.getByRole("status")).toHaveTextContent("Words changed.");
  });
  it("Edit can be cancelled and the words come back", () => {
    render(convo());
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Change the words"), { target: { value: "other" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(document.querySelector('[data-part="reply-ready"]')).toHaveTextContent("Yes, we have red Kanchi silk.");
  });
  describe("Don't send (owner, 31 Dec 2026: 'I need to cancel this dialog box, but no option')", () => {
    it("declines the waiting reply, the box is gone at once, a short line says nothing was sent, and the page is refreshed", async () => {
      let done!: () => void;
      const a = acts({ reject: vi.fn((_id: string) => new Promise<{ ok: true; message: string }>((resolve) => (done = () => resolve({ ok: true, message: "Declined." })))) });
      render(convo({ actions: a }));
      fireEvent.click(screen.getByRole("button", { name: "Don't send" }));
      expect(a.reject).toHaveBeenCalledWith(M(9));
      expect(document.querySelector('[data-part="reply-ready"]')).toBeNull(); // (before the answer has come)
      await act(async () => done());
      expect(screen.getByText("Not sent. Nothing went to the customer.")).toBeInTheDocument();
      expect(nav.refresh).toHaveBeenCalled();
      expect(a.approve).not.toHaveBeenCalled();
    });
    it("if the decline fails the box comes back with its words, and the error is said", async () => {
      const a = acts({ reject: vi.fn(async (_id: string) => ({ ok: false as const, error: "Could not do that." })) });
      render(convo({ actions: a }));
      await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Don't send" })));
      expect(document.querySelector('[data-part="reply-ready"]')).not.toBeNull();
      expect(screen.getByText("Could not do that.")).toBeInTheDocument();
    });
    it("a decline the page says is stale (decided or changed meanwhile) reads the chat again", async () => {
      const a = acts({ reject: vi.fn(async (_id: string) => ({ ok: false as const, error: "Already decided.", stale: true })) });
      render(convo({ actions: a }));
      await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Don't send" })));
      expect(nav.refresh).toHaveBeenCalled();
      expect(screen.getByText("Already decided.")).toBeInTheDocument();
    });
    it("is there for a person's own waiting message too, for everyone who may judge, and not for one who may not", () => {
      render(convo({ canJudge: true, waiting: { id: M(9), source: "owner", text: "It costs Rs 4,500", language: "en", media: [], reasons: [] } }));
      expect(screen.getByRole("button", { name: "Don't send" })).toBeInTheDocument();
      cleanup();
      render(convo({ canDecide: false, canJudge: false }));
      expect(screen.queryByRole("button", { name: "Don't send" })).toBeNull();
    });
  });
  it("Write my own: your own reply goes through the outbox and then the assistant's draft is declined", async () => {
    const a = acts();
    render(convo({ actions: a }));
    fireEvent.click(screen.getByRole("button", { name: "Write my own" }));
    expect(screen.getByText(/the assistant's draft is dropped/)).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("Type your message to Ravi…"), { target: { value: " Come on Saturday please. " } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(a.reply).toHaveBeenCalledWith(expect.stringMatching(/^[0-9a-f-]{36}$/), "Come on Saturday please.", "en", true); // the Owner/Admin: one press may send it (the API decides)
    expect(a.reject).toHaveBeenCalledWith(M(9));
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("one id per draft: a second press after a lost answer is the SAME message; changed words are a new one; a thrown reply never freezes the box (review of #1716)", async () => {
    const reply = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue({ ok: true as const, data: { status: "sent", reason: "owner_approved" } });
    render(convo({ waiting: null, actions: acts({ reply }) }));
    fireEvent.change(screen.getByPlaceholderText("Type your message to Ravi…"), { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(screen.getByRole("alert")).toHaveTextContent("We could not confirm it. Check the chat before sending again.");
    expect(screen.getByPlaceholderText("Type your message to Ravi…")).toHaveValue("Hello");
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(reply.mock.calls[1][0]).toBe(reply.mock.calls[0][0]);
    expect(screen.getByRole("status")).toHaveTextContent("Sent.");
    fireEvent.change(screen.getByPlaceholderText("Type your message to Ravi…"), { target: { value: "Another" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(reply.mock.calls[2][0]).not.toBe(reply.mock.calls[0][0]);
  });
  it("recheck N2: after a lost answer, changing the language is a new id (never a conflict); the same words and language keep it", async () => {
    const reply = vi.fn().mockRejectedValueOnce(new Error("lost")).mockRejectedValueOnce(new Error("lost")).mockResolvedValue({ ok: true as const, data: { status: "sent", reason: "owner_approved" } });
    render(convo({ waiting: null, actions: acts({ reply }) }));
    fireEvent.change(screen.getByPlaceholderText("Type your message to Ravi…"), { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(reply.mock.calls[1][0]).toBe(reply.mock.calls[0][0]);
    fireEvent.change(screen.getByRole("combobox", { name: "Language" }), { target: { value: "te" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(reply.mock.calls[2][2]).toBe("te");
    expect(reply.mock.calls[2][0]).not.toBe(reply.mock.calls[0][0]);
  });
  it("L1: after a lost answer, emptying the box drops the id: the same words typed later are a NEW message (never a replay that says 'Sent.')", async () => {
    const reply = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue({ ok: true as const, data: { status: "sent", reason: "owner_approved" } });
    render(convo({ waiting: null, actions: acts({ reply }) }));
    const box = screen.getByPlaceholderText("Type your message to Ravi…");
    fireEvent.change(box, { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    fireEvent.change(box, { target: { value: "" } });
    fireEvent.change(box, { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(reply.mock.calls[1][0]).not.toBe(reply.mock.calls[0][0]);
  });
  it("N6: the line after Send survives the chat being drawn again (a new key after a one-press refusal)", async () => {
    const reply = vi.fn(async () => ({ ok: true as const, data: { status: "needs_approval", reason: "auto_off", note: "mfa" as const } }));
    const { unmount } = render(convo({ waiting: null, actions: acts({ reply }) }));
    fireEvent.change(screen.getByPlaceholderText("Type your message to Ravi…"), { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(screen.getByRole("status")).toHaveTextContent(/two-step code/);
    unmount();
    render(convo({ waiting: WAITING }));
    expect(screen.getByRole("status")).toHaveTextContent(/two-step code/);
  });
  it("a plain reply does NOT decline the draft", async () => {
    const a = acts();
    render(convo({ actions: a }));
    fireEvent.change(screen.getByPlaceholderText("Type your message to Ravi…"), { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(a.reply).toHaveBeenCalled();
    expect(a.reject).not.toHaveBeenCalled();
  });
  it("the composer is ONE slim row (owner, 27 Dec 2026): the field that grows, a mic, a language, Send as an arrow, and a small 'i' behind which the long rules line stays", () => {
    render(convo());
    expect(screen.getByPlaceholderText("Type your message to Ravi…")).toBeInTheDocument();
    const row = document.querySelector('[data-part="composer-row"]') as HTMLElement;
    const box = document.querySelector('[data-part="composer"] textarea') as HTMLElement;
    expect(row).toContainElement(box); // the same field as Today: it grows to about five lines, Enter sends
    expect(within(row).queryByRole("button", { name: "Attach" })).toBeNull();
    expect(within(row).getByLabelText("Language")).toHaveValue("en");
    expect(within(row).getByRole("button", { name: "Send reply" })).toHaveAttribute("data-part", "composer-send");
    expect(box.style.overflowY).toBe("hidden"); // no scrollbar on an empty or short box
    expect(screen.queryByText(/follows the same rules as every message/)).toBeNull(); // behind the 'i'
    fireEvent.click(screen.getByRole("button", { name: "About replying" }));
    expect(screen.getByText(/follows the same rules as every message/)).toBeInTheDocument();
  });
  it("Enter sends and Shift+Enter is a new line (like Today); an empty box sends nothing", async () => {
    const reply = vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } }));
    render(convo({ actions: acts({ reply }) }));
    const box = screen.getByPlaceholderText("Type your message to Ravi…");
    fireEvent.keyDown(box, { key: "Enter" });
    expect(reply).not.toHaveBeenCalled();
    fireEvent.change(box, { target: { value: "Line one" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    expect(reply).not.toHaveBeenCalled();
    await act(async () => void fireEvent.keyDown(box, { key: "Enter" }));
    expect(reply).toHaveBeenCalledTimes(1);
  });
  it("a refused reply is said with its reason and the words stay", async () => {
    const a = acts({ reply: vi.fn(async () => ({ ok: false as const, kind: "forbidden" as const, error: "Your role cannot send replies." })) });
    render(convo({ actions: a }));
    fireEvent.change(screen.getByPlaceholderText("Type your message to Ravi…"), { target: { value: "Hello" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(screen.getByText("Your role cannot send replies.")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Type your message to Ravi…")).toHaveValue("Hello");
  });
  it("Sales sees the waiting reply but cannot send it; Viewer-like people get no composer", () => {
    render(convo({ canDecide: false, canReply: true }));
    const card = document.querySelector('[data-part="reply-ready"]') as HTMLElement;
    expect(within(card).queryByRole("button")).toBeNull();
    expect(card).toHaveTextContent("Only the owner or an admin can send this.");
    cleanup();
    render(convo({ canDecide: false, canReply: false }));
    expect(document.querySelector('[data-part="composer"]')).toBeNull();
  });
  it("Assistant: on/off is a switch; flipping it asks the action and shows the note when off", async () => {
    const a = acts();
    render(convo({ actions: a }));
    const sw = screen.getByRole("switch", { name: "Assistant: on" });
    expect(sw).toHaveAttribute("aria-checked", "true");
    await act(async () => void fireEvent.click(sw));
    expect(a.setAssistant).toHaveBeenCalledWith(false);
    expect(screen.getByRole("switch", { name: "Assistant: off" })).toHaveAttribute("aria-checked", "false");
    expect(screen.getByText("Your assistant will not answer this chat on its own. You reply yourself.")).toBeInTheDocument();
  });
  it("a switch that could not be saved goes back", async () => {
    const a = acts({ setAssistant: vi.fn(async () => ({ ok: false as const, error: "forbidden" })) });
    render(convo({ actions: a }));
    await act(async () => void fireEvent.click(screen.getByRole("switch")));
    expect(screen.getByRole("switch", { name: "Assistant: on" })).toBeInTheDocument();
  });
  it("the switch is locked for someone who may not flip it, and hidden where the flag is off", () => {
    render(convo({ switchState: "locked" }));
    expect(screen.getByRole("switch")).toBeDisabled();
    cleanup();
    render(convo({ switchState: "hidden" }));
    expect(screen.queryByRole("switch")).toBeNull();
  });
  it("the composer has a label for whom it is for (read by a screen reader), and 'Ask your assistant instead' sits behind the 'i' as a real button that opens the assistant", () => {
    const heard = vi.fn();
    window.addEventListener("sme:ask", heard);
    render(convo());
    expect(screen.getByLabelText("Message to Ravi")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "About replying" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask your assistant instead" }));
    expect(heard).toHaveBeenCalledTimes(1);
    window.removeEventListener("sme:ask", heard);
  });
  it("a customer who said STOP is told so; a closed 24 hours too", () => {
    render(convo({ thread: { ...THREAD, stopped: true } }));
    expect(screen.getByRole("note")).toHaveTextContent("This customer asked us to stop.");
    cleanup();
    render(convo({ thread: { ...THREAD, window_open: false } }));
    expect(screen.getByRole("note")).toBeInTheDocument();
  });
  describe("the 24 hour window is closed (owner, 16 Nov)", () => {
    const closed = { ...THREAD, window_open: false };
    const TPLS = [
      { id: "77777777-7777-4777-8777-777777777771", name: "missed_call_followup", language: "en", purpose: "followup", preview: "Hello Ravi, we tried to call you. Reply when you can.", variables: [{ key: "first_name", label: "First name", value: "Ravi" }, { key: "business_name", label: "Business name", value: "Sri Lakshmi Silks" }] },
      { id: "77777777-7777-4777-8777-777777777772", name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello Ravi, thank you for contacting Sri Lakshmi Silks.", variables: [] },
    ];
    it("offers 'Pick an approved template' with the preview and the filled-in values, no free text, and the button says Send template; only the template id is sent", async () => {
      const a = acts();
      render(convo({ thread: closed, templates: TPLS, actions: a }));
      expect(screen.getByRole("heading", { name: "Pick an approved template" })).toBeInTheDocument();
      expect(document.querySelector('[data-part="composer"] textarea')).toBeNull();
      expect(document.querySelector('[data-part="template-preview"]')).toHaveTextContent("Hello Ravi, we tried to call you.");
      fireEvent.click(document.querySelector('[data-part="template-expand"]') as HTMLElement); // "Show all" opens the values
      expect(document.querySelector('[data-part="template-variables"]')).toHaveTextContent("First name: Ravi · Business name: Sri Lakshmi Silks");
      expect(screen.queryByRole("textbox")).toBeNull();
      fireEvent.change(screen.getByRole("combobox"), { target: { value: TPLS[1].id } });
      expect(document.querySelector('[data-part="template-preview"]')).toHaveTextContent("thank you for contacting Sri Lakshmi Silks");
      await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send template" })));
      expect(a.sendTemplate).toHaveBeenCalledWith(TPLS[1].id);
      expect(a.reply).not.toHaveBeenCalled();
    });
    it("the note says how free text comes back, by first name, with the time the window closed, and sits in the flow (not over the list)", () => {
      render(convo({ thread: { ...closed, window_expires_at: "2026-11-12T04:00:00Z" }, templates: TPLS }));
      const note = document.querySelector('[data-part="window-note"]') as HTMLElement;
      expect(note).toHaveTextContent("This customer's 24 hours are over. Only a WhatsApp-approved template can go now. When Ravi writes again, you can type freely.");
      // the last customer message is at 03:00 UTC (Do you have red sarees?) on 13 Nov: the window closed 24 hours later, 14 Nov 08:30 India time, whatever the API's own field says
      expect(note).toHaveTextContent("Closed 14 Nov, 8:30 am.");
      expect(note.className).toContain("shrink-0"); // it never shrinks under the first bubble
      expect(document.querySelector('[data-part="chat-column"]')?.className).toContain("overflow-y-auto"); // a tall template block scrolls the column instead of clipping it
      expect(document.querySelector('[data-part="composer"]')?.textContent).not.toMatch(/Free text is off/); // said once, in the note (owner, 18 Nov)
    });
    it("never shows {{1}} to the owner: the preview is filled from the values, a missing value is an ellipsis", () => {
      const raw = [{ id: "77777777-7777-4777-8777-777777777771", name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello {{1}}, thanks from {{2}}, {{3}}.", variables: [{ key: "first_name", label: "First name", value: "Gowtham" }, { key: "business", label: "Business", value: "Sri Lakshmi Silks" }, { key: "x", label: "X", value: null }] }];
      render(convo({ thread: closed, templates: raw }));
      const preview = document.querySelector('[data-part="template-preview"]')!;
      expect(preview).toHaveTextContent("Hello Gowtham, thanks from Sri Lakshmi Silks, ….");
      expect(preview.querySelector('[data-part="template-text"]')?.className).toContain("line-clamp-2"); // two lines, "Show all" opens it
      expect(preview.textContent).not.toMatch(/\{\{/);
    });
    it("the Send template button sits in a sticky row of the scrolling column, so it is always in view", () => {
      render(convo({ thread: closed, templates: TPLS }));
      const row = document.querySelector('[data-row="template-send-row"]') as HTMLElement;
      expect(row.className).toContain("sticky");
      expect(row.className).toContain("bottom-0");
      expect(row.closest('[data-part="chat-column"]')).not.toBeNull();
      expect(within(row).getByRole("button", { name: "Send template" })).toBeInTheDocument();
    });
    it("templates show a plain name with the internal one small after it; an unknown name shows as readable words", () => {
      const more = [...TPLS, { id: "77777777-7777-4777-8777-777777777773", name: "brand_new_thing", language: "en", purpose: "x", preview: "Hi", variables: [] }];
      render(convo({ thread: closed, templates: more }));
      expect([...screen.getByRole("combobox").querySelectorAll("option")].map((o) => o.textContent)).toEqual(["Sorry we missed your call", "Thanks for your enquiry", "Brand new thing"]);
      expect(document.querySelector('[data-part="template-internal"]')).toHaveTextContent("missed_call_followup");
    });
    it("says plainly when no template is approved, and when the list could not be read; nothing can be sent either way", () => {
      render(convo({ thread: closed, templates: [] }));
      expect(document.querySelector('[data-part="template-none"]')).toHaveTextContent("no approved template in this chat's language yet");
      expect(screen.queryByRole("button", { name: "Send template" })).toBeNull();
      cleanup();
      render(convo({ thread: closed, templates: null }));
      expect(document.querySelector('[data-part="template-none"]')).toHaveTextContent("could not be loaded");
      expect(screen.queryByRole("button", { name: "Send template" })).toBeNull();
    });
    it("both composers carry the marker that sends the floating orb away on a phone (it could cover Send at some scroll position)", () => {
      render(convo());
      expect(document.querySelector('[data-part="composer"]')).toHaveAttribute("data-orb-avoid");
      cleanup();
      render(convo({ thread: { ...THREAD, window_open: false }, templates: [] }));
      expect(document.querySelector('[data-part="composer"][data-mode="template"]')).toHaveAttribute("data-orb-avoid");
    });
    it("an open window keeps the free-text composer", () => {
      render(convo());
      expect(document.querySelector('[data-part="composer"] textarea')).not.toBeNull();
      expect(screen.queryByRole("button", { name: "Send template" })).toBeNull();
    });
  });
  describe("a message that was not sent (owner, 16 Nov)", () => {
    const withOut = (item: Record<string, unknown>, windowOpen: boolean) =>
      parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: windowOpen, window_expires_at: null, next_before: null, items: [{ direction: "out", id: M(5), at: "2026-11-13T03:30:00Z", text: "Do come on Sunday.", status: "blocked", ...item }] });
    it("a closed 24 hours says why in one line and offers 'Pick a template', which takes you to the template picker", () => {
      render(convo({ thread: withOut({ reason: "no_inbound_window" }, false), waiting: null, templates: [{ id: "77777777-7777-4777-8777-777777777771", name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello", variables: [] }] }));
      const note = document.querySelector('[data-part="not-sent"]') as HTMLElement;
      expect(note).toHaveTextContent("The 24-hour rule stopped it");
      const go = within(note).getByRole("button", { name: "Pick a template" });
      go.scrollIntoView = vi.fn();
      Element.prototype.scrollIntoView = vi.fn();
      fireEvent.click(go);
      expect(document.getElementById(`${(document.querySelector('[data-part="composer"] select') as HTMLElement).id}`)).toHaveFocus();
    });
    it("WhatsApp's own word wins over the outbox reason; a failed send with the window open offers 'Write it again', which puts the words back in the box", () => {
      render(convo({ thread: withOut({ status: "failed", reason: "send_failed", failure_code: "timeout" }, true), waiting: null }));
      const note = document.querySelector('[data-part="not-sent"]') as HTMLElement;
      expect(note).toHaveTextContent("WhatsApp did not answer in time.");
      fireEvent.click(within(note).getByRole("button", { name: "Write it again" }));
      expect(document.querySelector<HTMLTextAreaElement>('[data-part="composer"] textarea')!.value).toBe("Do come on Sunday.");
    });
    it("WhatsApp not set up links to the setup page (Owner and Admin only); a customer who said STOP, or no opt-in, has the reason and no button", () => {
      render(convo({ thread: withOut({ reason: "no_key" }, true), waiting: null }));
      expect(within(document.querySelector('[data-part="not-sent"]') as HTMLElement).getByRole("link", { name: "Set up WhatsApp" })).toHaveAttribute("href", `${BASE}/integrations/whatsapp`);
      cleanup();
      render(convo({ thread: withOut({ reason: "no_key" }, true), waiting: null, canDecide: false }));
      expect(within(document.querySelector('[data-part="not-sent"]') as HTMLElement).queryByRole("link")).toBeNull();
      cleanup();
      render(convo({ thread: withOut({ reason: "stopped" }, true), waiting: null }));
      const note = document.querySelector('[data-part="not-sent"]') as HTMLElement;
      expect(note).toHaveTextContent("The customer asked us to stop");
      expect(within(note).queryByRole("button")).toBeNull();
      expect(within(note).queryByRole("link")).toBeNull();
    });
    it("C1's not_sent wins: its sentence is the line, its next_step is under it, and its action word picks the button", () => {
      const ns = (action: string, extra: Record<string, unknown> = {}) => ({ code: "x", text: "The customer has not agreed to WhatsApp yet.", next_step: "Ask them to agree first.", action, ...extra });
      const TPL = [{ id: "77777777-7777-4777-8777-777777777771", name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello", variables: [] }];
      const cases: [string, string | null, string | null][] = [
        ["open_consent", "Open consent", `${BASE}/customers/${L1}`],
        ["check_number", "Check the number", `${BASE}/customers/${L1}`],
        ["open_approvals", "Open approvals", `${BASE}/outbox`],
        ["open_templates", "Open templates", `${BASE}/chats/templates`],
        ["open_settings", "Open WhatsApp settings", `${BASE}/integrations/whatsapp`],
        ["wait", null, null],
        ["none", null, null],
        ["a_word_this_screen_does_not_know", null, null],
      ];
      for (const [action, label, href] of cases) {
        render(convo({ thread: withOut({ not_sent: ns(action) }, true), waiting: null }));
        const note = document.querySelector('[data-part="not-sent"]') as HTMLElement;
        expect(note).toHaveTextContent("The customer has not agreed to WhatsApp yet.");
        expect(note.querySelector('[data-part="next-step-text"]')).toHaveTextContent("Ask them to agree first.");
        if (label) expect(within(note).getByRole("link", { name: label })).toHaveAttribute("href", href as string);
        else expect(within(note).queryByRole("link")).toBeNull();
        expect(within(note).queryByRole("button")).toBeNull();
        cleanup();
      }
      render(convo({ thread: withOut({ not_sent: ns("send_template", { text: "The 24 hours are over." }) }, false), waiting: null, templates: TPL }));
      expect(within(document.querySelector('[data-part="not-sent"]') as HTMLElement).getByRole("button", { name: "Pick a template" })).toBeInTheDocument();
      cleanup();
      render(convo({ thread: withOut({ not_sent: ns("open_approvals") }, true), waiting: null, canDecide: false }));
      expect(within(document.querySelector('[data-part="not-sent"]') as HTMLElement).queryByRole("link")).toBeNull(); // approvals and settings are for the Owner and Admin
    });
    it("a message that went (not_sent null) shows no explanation; a not_sent that is not the contract's shape is ignored and the old reading stays", () => {
      render(convo({ thread: withOut({ status: "sent", delivery: "read", not_sent: null }, true), waiting: null }));
      expect(document.querySelector('[data-part="not-sent"]')).toBeNull();
      cleanup();
      render(convo({ thread: withOut({ reason: "stopped", not_sent: { nonsense: true } }, true), waiting: null }));
      expect(document.querySelector('[data-part="not-sent"]')).toHaveTextContent("The customer asked us to stop");
    });
    it("a message a person rejected says who chose, in the owner's words ('You or your team chose not to send this.'); every reason says who or what stopped it (WhatsApp, Meta, the 24-hour rule, you)", () => {
      render(convo({ thread: withOut({ reason: "owner_rejected", not_sent: { code: "owner_rejected", text: "A person rejected it.", next_step: "Write a new message if you still want to send one.", action: "none" } }, true), waiting: null }));
      const note = document.querySelector('[data-part="not-sent"]') as HTMLElement;
      expect(note).toHaveTextContent("You or your team chose not to send this.");
      expect(note).not.toHaveTextContent("A person rejected it");
      expect(note.querySelector('[data-part="next-step-text"]')).toHaveTextContent("Write a new message if you still want to send one.");
      // every closed word C1 sends has our sentence, and none leaves out who or what stopped it
      const codes = ["window_closed", "no_inbound_window", "template_required", "template_missing", "recipient_unreachable", "unreachable", "rejected", "rate_limited", "throughput", "timeout", "adapter_error", "not_configured", "not_delivered_health", "spam_limited", "opted_out_marketing", "template_params", "template_paused", "template_disabled", "token_expired", "bad_request", "other_error", "send_failed", "stopped", "erased", "no_opt_in", "no_key", "daily_limit", "switch_off", "no_contact", "no_phone", "owner_rejected", "auto_off", "needs_approval", "quiet_hours", "blocked"];
      for (const c of codes) {
        expect(W[`chats6.ns.${c}`], c).toBeTruthy();
        expect(W[`chats6.ns.${c}.next`], `${c} next`).toBeTruthy();
      }
      for (const c of ["window_closed", "no_inbound_window"]) expect(W[`chats6.ns.${c}`], c).toMatch(/24-hour rule/);
      for (const c of ["recipient_unreachable", "rejected", "rate_limited", "timeout", "adapter_error", "not_delivered_health", "bad_request", "send_failed", "other_error", "token_expired", "not_configured"]) expect(W[`chats6.ns.${c}`], c).toMatch(/WhatsApp/);
      for (const c of ["template_paused", "template_disabled"]) expect(W[`chats6.ns.${c}`], c).toMatch(/Meta/);
      for (const c of ["owner_rejected", "auto_off", "needs_approval"]) expect(W[`chats6.ns.${c}`], c).toMatch(/you/i);
    });
    it("a blocked message with no reason at all still says that it could not be sent", () => {
      render(convo({ thread: withOut({ reason: null }, true), waiting: null }));
      expect(document.querySelector('[data-part="not-sent"]')).toHaveTextContent("It could not be sent.");
    });
  });
  it("marks the chat read when it opens and looks again every 20 seconds while in view", () => {
    vi.useFakeTimers();
    const a = acts();
    render(convo({ actions: a }));
    expect(a.markRead).toHaveBeenCalledTimes(1);
    act(() => void vi.advanceTimersByTime(20_000));
    expect(nav.refresh).toHaveBeenCalledTimes(1);
  });
  it("on a phone it has a way back to the list and to the customer card", () => {
    render(convo());
    expect(screen.getByRole("link", { name: "All chats" })).toHaveAttribute("href", `${BASE}/chats`);
    expect(document.querySelector('[data-part="chat-card-link"]')).toHaveAttribute("href", `${BASE}/chats/${L1}?card=1`);
  });
});

const HEAD = parseCustomerHead({ status: "new", display_name: "Ravi Kumar", source: "whatsapp", profile: { need: "Hi, I saw your ad. Do you have red Kanchi silk sarees for a wedding?", product: "Red Kanchi silk sarees", quantity: "20", budget: "₹8,000 each", timeline: "Wedding on 2 Dec", city: "Guntur" } });
const TL = parseTimeline({
  items: [
    { kind: "quote", at: "2026-11-13T05:00:00Z", text: "Quote 12", target: { type: "quote", id: "cccccccc-cccc-4ccc-8ccc-000000000001" }, detail: { status: "draft", total_paise: 16_000_000 } },
    { kind: "message_in", at: "2026-11-13T03:00:00Z", text: "Do you have red sarees?", target: { type: "enquiry", id: "x" }, detail: {} },
    { kind: "call", at: "2026-11-12T03:00:00Z", text: "Asked about red sarees", target: { type: "phone_call", id: "y" }, detail: {} },
  ],
});
describe("photos in the chat (owner, 23 Dec 2026)", () => {
  const at = "2026-11-13T03:30:00Z";
  const withItems = (...items: Record<string, unknown>[]) => parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, items });
  const sent = (media: unknown[] | undefined, token = "1") => withItems({ direction: "out", id: M(3), at, text: "The red one.", status: "sent", delivery: "read", photos: 2, by: "owner", media: media ?? [1, 2].map((n) => ({ position: n, thumb_url: `https://img.example.test/${n}_t.jpg?token=${token}`, url: `https://img.example.test/${n}.jpg?token=${token}` })) });
  const pics = () => [...document.querySelectorAll<HTMLImageElement>('[data-part="chat-photos"] img')];

  it("shows the pictures small, each a button with words, with the caption and no count; the box has its size before they load", () => {
    render(convo({ thread: sent(undefined), waiting: null }));
    expect(pics().map((i) => i.alt)).toEqual(["Photo 1 of 2 sent with this message", "Photo 2 of 2 sent with this message"]);
    expect(pics()[0].src).toContain("1_t.jpg");
    expect(pics()[0].closest("button")!.className).toContain("aspect-[4/5]");
    expect(document.body).toHaveTextContent("The red one.");
    expect(document.body).not.toHaveTextContent("Photos: 2");
  });
  it("a tap shows the larger picture; Escape closes it and the focus comes back", () => {
    render(convo({ thread: sent(undefined), waiting: null }));
    const small = screen.getByRole("button", { name: "Photo 2 of 2 sent with this message" });
    small.focus();
    fireEvent.click(small);
    const sheet = screen.getByRole("dialog", { name: "Photo 2 of 2 sent with this message" });
    expect(within(sheet).getByRole<HTMLImageElement>("img").src).toContain("/2.jpg?");
    expect(within(sheet).getByRole("button", { name: "Close" })).toHaveFocus();
    fireEvent.keyDown(sheet, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(small).toHaveFocus();
  });
  it("a loaded picture keeps its link when the chat is read again (no second download); one that failed takes the new link once, then says so calmly", () => {
    const { rerender } = render(convo({ thread: sent(undefined, "1"), waiting: null }));
    fireEvent.load(pics()[0]);
    fireEvent.error(pics()[1]);
    expect(document.querySelectorAll('[data-part="photo-missing"]')).toHaveLength(1);
    expect(document.querySelector('[data-part="photo-missing"]')).toHaveTextContent("Photo not available");
    rerender(convo({ thread: sent(undefined, "2"), waiting: null }));
    expect(pics().map((i) => new URL(i.src).searchParams.get("token"))).toEqual(["1", "2"]);
    fireEvent.error(pics()[1]);
    rerender(convo({ thread: sent(undefined, "3"), waiting: null }));
    expect(pics()).toHaveLength(1);
    expect(document.querySelector('[data-part="photo-missing"]')).toHaveTextContent("Photo not available");
  });
  it("a link the API could not make is the same calm box; an API from before the pictures keeps the count", () => {
    render(convo({ thread: sent([{ position: 1, thumb_url: null, url: null }]), waiting: null }));
    expect(document.querySelector('[data-part="photo-missing"]')).toHaveTextContent("Photo not available");
    cleanup();
    render(convo({ thread: withItems({ direction: "out", id: M(3), at, text: "The red one.", status: "sent", photos: 2, by: "owner" }), waiting: null }));
    expect(document.body).toHaveTextContent("Photos: 2");
  });
  it("a photo from the customer: where to open it, and the phone only when the shop kept WhatsApp on it", () => {
    const thread = withItems({ direction: "in", id: M(2), at, text: "[image]" });
    const line = () => document.querySelector('[data-part="photo-elsewhere"]');
    render(convo({ thread, waiting: null, phoneApp: true }));
    expect(line()).toHaveTextContent("Photo received. Open it in WhatsApp on the business's phone.");
    expect(document.body).not.toHaveTextContent("[image]");
    cleanup();
    render(convo({ thread, waiting: null }));
    expect(line()).toHaveTextContent("Photo received. It cannot be shown here.");
    cleanup();
    render(convo({ thread: withItems({ direction: "out", id: M(2), at, text: "[image]", status: "sent", by: "phone" }), waiting: null }));
    expect(line()).toHaveTextContent("Photo sent from the business's phone.");
  });
});

describe("WhatsApp is not connected (owner, 23 Dec 2026)", () => {
  const box = () => document.querySelector<HTMLTextAreaElement>('[data-part="composer"] textarea')!;
  const send = () => screen.getByRole("button", { name: "Send reply" });
  const note = () => document.querySelector('[data-part="not-connected"]');
  it("says so before the person types, with the way to connect; the box is closed and nothing can be sent", () => {
    const actions = acts();
    render(convo({ notConnected: true, actions }));
    expect(note()).toHaveTextContent("WhatsApp is not connected. Messages cannot be sent from here now.");
    expect(screen.getByRole("link", { name: "Connect WhatsApp" })).toHaveAttribute("href", `${BASE}/integrations/whatsapp`);
    expect(box()).toBeDisabled();
    expect(send()).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled(); // the assistant's waiting reply would only fail too
    fireEvent.submit(box().closest("form")!);
    expect(actions.reply).not.toHaveBeenCalled();
  });
  it("Sales is told to ask the owner and gets no link they may not use", () => {
    render(convo({ notConnected: true, canDecide: false }));
    expect(note()).toHaveTextContent("Ask the owner to connect it.");
    expect(screen.queryByRole("link", { name: "Connect WhatsApp" })).toBeNull();
  });
  it("not known (missing) claims nothing: the box is open", () => {
    render(convo());
    expect(note()).toBeNull();
    expect(box()).toBeEnabled();
  });
  it("words already typed stay when the connection goes, when the chat is drawn anew, and after connecting; then they can be sent", async () => {
    const actions = acts();
    const { rerender } = render(convo({ waiting: null, actions }));
    fireEvent.change(box(), { target: { value: "Yes, we have it" } });
    rerender(convo({ waiting: null, actions, notConnected: true }));
    expect(box()).toHaveValue("Yes, we have it");
    expect(box()).toBeEnabled();
    expect(send()).toBeDisabled();
    fireEvent.submit(box().closest("form")!);
    expect(actions.reply).not.toHaveBeenCalled();
    cleanup(); // the person went to connect
    render(convo({ waiting: null, actions }));
    expect(box()).toHaveValue("Yes, we have it");
    await act(async () => void fireEvent.click(send()));
    expect(actions.reply).toHaveBeenCalledWith(expect.any(String), "Yes, we have it", "en", true);
    expect(box()).toHaveValue("");
  });
  it("a reply that failed because the connection went at that moment keeps the words, and the assistant's draft", async () => {
    const actions = acts({ reply: vi.fn(async () => ({ ok: true as const, data: { status: "failed", reason: "", failure: "not_configured" } })) });
    render(convo({ actions }));
    fireEvent.click(screen.getByRole("button", { name: "Write my own" }));
    fireEvent.change(box(), { target: { value: "My own words" } });
    await act(async () => void fireEvent.click(send()));
    expect(box()).toHaveValue("My own words");
    expect(actions.reject).not.toHaveBeenCalled();
  });
  it("a closed window: the template cannot be sent either, and the 24 hour note does not contradict it", () => {
    const actions = acts();
    render(convo({ notConnected: true, waiting: null, actions, thread: { ...THREAD, window_open: false }, templates: [{ id: M(7), name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello", variables: [] }] }));
    expect(document.querySelector('[data-part="window-note"]')).toBeNull();
    fireEvent.submit(document.querySelector('[data-mode="template"]')!);
    expect(actions.sendTemplate).not.toHaveBeenCalled();
  });
});

describe("the typed words, their language and the id stay together (review of #1731)", () => {
  const box = () => document.querySelector<HTMLTextAreaElement>('[data-part="composer"] textarea')!;
  const type = (v: string) => fireEvent.change(box(), { target: { value: v } });
  const press = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
  const sent = { ok: true as const, data: { status: "sent", reason: "owner_approved" } };

  it("a lost answer, then the chat is drawn anew: Send is the SAME message, in the same language", async () => {
    const reply = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue(sent);
    const actions = acts({ reply });
    render(convo({ waiting: null, actions }));
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "te" } });
    type("Yes, we have it");
    await press();
    cleanup();
    render(convo({ waiting: null, actions }));
    expect(box()).toHaveValue("Yes, we have it");
    expect(screen.getByLabelText("Language")).toHaveValue("te");
    await press();
    expect(reply.mock.calls[1].slice(0, 3)).toEqual(reply.mock.calls[0].slice(0, 3));
    expect(box()).toHaveValue("");
  });
  it("the answer comes after the person left the chat: the box is empty when they come back; words typed since are kept", async () => {
    let answer: (v: typeof sent) => void = () => undefined;
    const actions = acts({ reply: vi.fn(() => new Promise<typeof sent>((r) => (answer = r))) });
    render(convo({ waiting: null, actions }));
    type("Yes, we have it");
    await press();
    cleanup();
    await act(async () => answer(sent));
    render(convo({ waiting: null, actions }));
    expect(box()).toHaveValue("");
    type("First");
    await press();
    type("Something new");
    await act(async () => answer(sent));
    expect(box()).toHaveValue("Something new");
  });
  it("the sign-in page (every sign-out and lost session goes there) forgets everything, and an answer that comes later brings nothing back; page to page keeps it", async () => {
    let answer: (v: typeof sent) => void = () => undefined;
    const actions = acts({ reply: vi.fn(() => new Promise<typeof sent>((r) => (answer = r))) });
    const { rerender } = render(convo({ waiting: null, actions }));
    type("Private words");
    rerender(<p>another page</p>);
    rerender(convo({ waiting: null, actions }));
    expect(box()).toHaveValue("Private words");
    await press();
    rerender(<LoginForm next="/app" />);
    expect(readTyped(typedKey("u1", L1)).text).toBe("");
    await act(async () => answer({ ok: true, data: { status: "failed", reason: "" } }));
    expect(readTyped(typedKey("u1", L1))).toMatchObject({ text: "", ids: {} });
  });
  it("another person never sees them, also when only the signed-in person changes under the page", () => {
    const { rerender } = render(convo({ waiting: null }));
    type("Private words");
    rerender(convo({ waiting: null, userId: "u2" }));
    expect(box()).toHaveValue("");
    expect(readTyped(typedKey("u1", L1)).text).toBe("");
  });
  it("a template that did not go is never said in green", async () => {
    const actions = acts({ sendTemplate: vi.fn(async () => ({ ok: true as const, data: { status: "failed", reason: "", failure: "timeout" } })) });
    const thread = { ...THREAD, window_open: false };
    render(convo({ waiting: null, actions, thread, templates: [{ id: M(7), name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello", variables: [] }] }));
    await act(async () => void fireEvent.submit(document.querySelector('[data-mode="template"]')!));
    expect(actions.sendTemplate).toHaveBeenCalledTimes(1);
    expect(document.querySelector('p[role="alert"].text-red-text')).not.toBeNull();
    expect(document.querySelector('p[role="status"].text-green-text')).toBeNull();
  });
});

describe("the customer card", () => {
  const card = (over: Partial<React.ComponentProps<typeof CustomerCard>> = {}) => render(<CustomerCard words={W} base={BASE} now={NOW} backHref={`${BASE}/chats/${L1}`} leadId={L1} name="Ravi Kumar" head={HEAD} timeline={TL.items} source="WhatsApp" approve={async () => decision("Approved.")} {...over} />);
  it("Edit name stands at the person's name for a role that may change it; nobody else sees it", () => {
    card();
    expect(screen.queryByRole("button", { name: "Edit name" })).toBeNull();
    cleanup();
    render(<CustomerCard words={{ ...W, ...wordsFor("en", ["ename."]) }} base={BASE} now={NOW} backHref="#" leadId={L1} name="Ravi Kumar" head={HEAD} timeline={[]} source={null} approve={null} editName={{ name: "Ravi Kumar", save: async () => ({ ok: true }) }} />);
    expect(screen.getByRole("button", { name: "Edit name" })).toBeInTheDocument();
  });
  it("History can be folded (owner 5 Dec 2026): a native details section, open to begin with, its heading is the summary", () => {
    card();
    const d = document.querySelector('details[data-part="chat-history"]') as HTMLDetailsElement;
    expect(d).not.toBeNull();
    expect(d.open).toBe(true);
    expect(d.querySelector("summary h3")).toHaveTextContent("History");
    d.open = false;
    expect(d.open).toBe(false);
  });
  it("name, where from, interested in, how many, budget, event", () => {
    card();
    const c = document.querySelector('[data-chat="customer"]') as HTMLElement;
    expect(within(c).getByRole("heading", { level: 3, name: "Customer" })).toBeInTheDocument();
    for (const t of ["Name", "Ravi Kumar", "Came from", "WhatsApp", "Interested in", "Red Kanchi silk sarees", "How many", "20", "Budget", "₹8,000 each", "Event", "Wedding on 2 Dec"]) expect(c).toHaveTextContent(t);
    expect(c).not.toHaveTextContent("I saw your ad"); // "Interested in" is the extracted product, never the raw first message (owner, 16 Nov)
    expect(within(c).getByRole("link", { name: /Open customer/ })).toHaveAttribute("href", `${BASE}/customers/${L1}`);
  });
  it("leaves the 'Interested in' row out when the API sent no product (the raw words are not shown instead)", () => {
    const head = parseCustomerHead({ status: "new", display_name: "Ravi Kumar", source: "whatsapp", profile: { need: "Hi, I saw your ad.", quantity: "20" } });
    card({ head });
    const c = document.querySelector('[data-chat="customer"]') as HTMLElement;
    expect(c).not.toHaveTextContent("Interested in");
    expect(c).not.toHaveTextContent("I saw your ad");
  });
  it("the open quote with Approve, and a history of what the chat does not show: the call and the quote, never the messages (owner, 23 Dec 2026)", async () => {
    card();
    const q = document.querySelector('[data-part="chat-quote"]') as HTMLElement;
    expect(q).toHaveTextContent("₹1,60,000");
    expect(q).toHaveTextContent("Quote 12");
    await act(async () => void fireEvent.click(within(q).getByRole("button", { name: "Approve" })));
    expect(q).toHaveTextContent("Quote approved");
    const h = document.querySelector('[data-part="chat-history"]') as HTMLElement;
    expect(h.querySelectorAll("li")).toHaveLength(2);
    expect(h).toHaveTextContent("Call");
    expect(h).not.toHaveTextContent("Message from them");
    expect(h).not.toHaveTextContent("Do you have red sarees?");
    expect(h).toHaveTextContent("Asked about red sarees");
  });
  it("reads that failed say so in their place, and the rest still draws", () => {
    card({ head: null, timeline: null, source: null });
    // the customer, the calls and the orders say "could not be loaded" with a Try again (never "none"); the quote and the history keep their own words
    expect(screen.getAllByText("This could not be loaded.").length).toBeGreaterThanOrEqual(3);
    expect(screen.getAllByRole("button", { name: "Try again" }).length).toBeGreaterThanOrEqual(3);
    expect(screen.queryByText("No calls or visits yet.")).toBeNull();
    expect(screen.getAllByText("Could not be read right now.").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("heading", { level: 3, name: "Customer" })).toBeInTheDocument();
  });
  it("no quote, no history: it says so; nothing known about what they want", () => {
    card({ head: parseCustomerHead({ status: "new", display_name: "Ravi", profile: null }), timeline: [], source: null });
    expect(screen.getByText("No quote yet.")).toBeInTheDocument();
    expect(screen.getByText("No recent calls, visits, quotes or orders.")).toBeInTheDocument();
    expect(screen.getByText("Nothing is known about what they want yet.")).toBeInTheDocument();
  });
  it("Sales sees the quote but has no Approve", () => {
    card({ approve: null });
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(document.querySelector('[data-part="chat-quote"]')).toHaveTextContent("₹1,60,000");
  });
});

describe("the Chats page", () => {
  const props = (over: Partial<React.ComponentProps<typeof ChatsV6>> = {}): React.ComponentProps<typeof ChatsV6> => ({
    userId: "u1", words: W, lang: "en", base: BASE, filter: "all", q: "", chats: CHATS, waiting: new Set([L1]), now: NOW, olderHref: null, selectedId: null, card: false, conversation: null, customer: null, help: <i data-help />, connectHref: `${BASE}/integrations/whatsapp`, ...over,
  });
  const open = (): Partial<React.ComponentProps<typeof ChatsV6>> => ({
    selectedId: L1,
    conversation: { userId: "u1", leadId: L1, name: "Ravi Kumar", thread: THREAD, waiting: WAITING, canDecide: true, canReply: true, assistantOn: true, switchState: "free", teach: null, actions: acts() },
    customer: { leadId: L1, name: "Ravi Kumar", head: HEAD, timeline: TL.items, source: "WhatsApp", approve: null },
  });
  it("three columns: the chats, a place to pick one, and (with a chat) the customer", () => {
    render(<ChatsV6 {...props()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Conversations" })).toBeInTheDocument();
    expect(document.querySelector('[data-chats="list"]')).not.toBeNull();
    expect(document.querySelector('[data-part="chat-pick"]')).toHaveTextContent("Pick a chat to read it here.");
    expect(document.querySelector("[data-help]")).not.toBeNull();
    cleanup();
    render(<ChatsV6 {...props(open())} />);
    expect(document.querySelector('[data-chats="list"]')).not.toBeNull();
    expect(document.querySelector('[data-chat="conversation"]')).not.toBeNull();
    expect(document.querySelector('[data-chat="customer"]')).not.toBeNull();
  });
  it("on a phone one column shows at a time: the list, then the chat, then the customer card", () => {
    const col = (n: number) => (document.querySelector("main > div > div:nth-child(" + n + ")") as HTMLElement).className;
    render(<ChatsV6 {...props()} />);
    expect(col(1)).not.toContain("hidden");
    expect(col(2)).toMatch(/^hidden/);
    cleanup();
    render(<ChatsV6 {...props(open())} />);
    expect(col(1)).toMatch(/hidden lg:flex/);
    expect(col(2)).not.toMatch(/^hidden/);
    expect(col(3)).toMatch(/^hidden/);
    cleanup();
    render(<ChatsV6 {...props({ ...open(), card: true })} />);
    expect(col(2)).toMatch(/^hidden/);
    expect(col(3)).not.toMatch(/^hidden/);
  });
  it("no chats at all: the empty page shows its next step", () => {
    render(<ChatsV6 {...props({ chats: [] })} />);
    expect(document.querySelector('[data-part="empty-next"]')).toHaveTextContent("No chats yet");
    expect(screen.getByRole("link", { name: "Connect WhatsApp" })).toHaveAttribute("href", `${BASE}/integrations/whatsapp`);
  });
  it("a list or a chat that could not be read says so", () => {
    render(<ChatsV6 {...props({ chats: null, selectedId: L1, conversation: null })} />);
    expect(screen.getAllByRole("alert").map((a) => a.textContent)).toEqual(["Your chats could not be read right now. Try again in a minute.", "This chat could not be read right now. Try again in a minute."]);
  });
});

void waitFor;

describe("honest counts (review, 25 Dec 2026): a list that is only part of the chats shows no numbers", () => {
  const list = (over: Partial<React.ComponentProps<typeof ChatList>> = {}) => render(<ChatList words={W} base={BASE} filter="all" q="" chats={CHATS} waiting={new Set([L1])} selectedId={null} now={NOW} olderHref={null} {...over} />);
  it("with an Older page (or reached through it) the chips carry no numbers; whole list: as before", () => {
    list({ olderHref: `${BASE}/chats?before=x`, partial: true });
    expect(document.querySelector('[data-filter="all"]')?.textContent).toBe("All");
    expect(document.querySelector('[data-filter="all"] .tabular-nums')).toBeNull();
    cleanup();
    list();
    expect(document.querySelector('[data-filter="all"] .tabular-nums')).not.toBeNull();
  });
});

describe("one 'Not a customer' button, waiting entries, a taller message area, payment_needed (owner, 26 Dec 2026)", () => {
  const WNC = wordsFor("en", ["chats6.", "wa.", "nc.", "apierr.", "today.err.", "dst.teach", "outbox.reason.", "outbox.flag."], ["dta.btn.working"]);
  const ok = async () => ({ ok: true as const });
  const customer = { yes: vi.fn(ok), check: vi.fn(async () => ({ ok: true as const, data: { canPress: true, refused: null, visits: [], otherContacts: 0 } })), mark: null };
  const many = parseThread({
    lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, customer_check: "yes",
    items: [
      { direction: "in", id: M(1), at: "2026-11-13T03:00:00Z", text: "Hello" },
      { direction: "out", id: M(2), at: "2026-11-13T03:10:00Z", text: "", status: "queued", reason: null },
      { direction: "out", id: M(3), at: "2026-11-13T03:20:00Z", text: "   ", status: "needs_approval", reason: "money" },
      { direction: "in", id: M(4), at: "2026-11-13T03:30:00Z", text: "" },
    ],
  });
  /** the profile panel's spot for "Not a customer" (the Chats page draws it in the customer card; a Conversation alone needs one in the document) */
  const slot = () => {
    document.querySelectorAll('[data-part="profile-check-slot"]').forEach((e) => e.remove());
    const el = document.createElement("div");
    el.setAttribute("data-part", "profile-check-slot");
    document.body.appendChild(el);
  };
  const show = (thread = many) => (slot(), render(<Conversation words={WNC} userId="u1" leadId={L1} name="Ravi Kumar" thread={thread} waiting={null} canDecide canReply assistantOn switchState="free" teach={teach()} actions={acts()} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source="WhatsApp" now={NOW} customer={customer} />));
  it("'Not a customer' is ONE real button, in the profile panel, however many messages or empty entries the chat has; never an underlined link", () => {
    show();
    const btns = screen.getAllByRole("button", { name: "Not a customer" });
    expect(btns).toHaveLength(1);
    expect(btns[0].closest('[data-part="profile-check-slot"]')).not.toBeNull(); // in the profile, not in the header
    expect(document.querySelector("header [data-act='customer-no-later']")).toBeNull();
    expect(btns[0].tagName).toBe("BUTTON");
    expect(btns[0].className).not.toMatch(/underline/);
    expect(btns[0].className).toMatch(/min-h-11/);
  });
  it("an entry with no words, no picture and no photo count is never an empty bubble: ours says it waits, the customer's is left out", () => {
    show();
    expect(document.querySelectorAll("li[data-direction]")).toHaveLength(3);
    const waits = [...document.querySelectorAll('[data-part="entry-waiting"]')];
    expect(waits).toHaveLength(2);
    expect(waits[0]).toHaveTextContent("Waiting: goes out when the customer replies.");
  });
  it("the message area keeps a real height (at least 18rem, half the screen) instead of 12rem with its own scroll bar", () => {
    show();
    const ol = document.querySelector("ol[aria-label]");
    expect(ol?.parentElement?.className).toMatch(/min-h-\[max\(18rem,50svh\)\]/);
  });
  it("a failed message with the reason payment_needed says what to do in Meta's WhatsApp Manager; other_error keeps its sentence", () => {
    const t = (code: string) => parseThread({
      lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null,
      items: [{ direction: "out", id: M(5), at: "2026-11-13T03:00:00Z", text: "Price list", status: "failed", delivery: "failed", delivery_error: code, not_sent: { code, text: "x", next_step: null, action: "none" } }],
    });
    show(t("payment_needed"));
    expect(document.body).toHaveTextContent("WhatsApp did not deliver this: your WhatsApp account at Meta has no payment method.");
    expect(document.body).toHaveTextContent("Add one in WhatsApp Manager, then try again.");
    cleanup();
    show(t("other_error"));
    expect(document.body).toHaveTextContent("WhatsApp could not deliver it and did not say why.");
  });
  it("the page refreshing itself again and again keeps exactly ONE 'Not a customer' button, the same nodes (so the scroll place and the typed words stay)", () => {
    const { rerender } = show();
    const ol = document.querySelector("ol[aria-label]") as HTMLElement;
    ol.scrollTop = 40;
    const btn = screen.getByRole("button", { name: "Not a customer" });
    for (let i = 0; i < 6; i++) {
      rerender(<Conversation words={WNC} userId="u1" leadId={L1} name="Ravi Kumar" thread={parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, customer_check: "yes", items: many.items.map((m) => ({ direction: m.direction, id: m.id, at: m.at, text: m.text, status: m.status ?? undefined, reason: m.reason ?? undefined })) })} waiting={null} canDecide canReply assistantOn switchState="free" teach={teach()} actions={acts()} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source="WhatsApp" now={NOW + i * 20_000} customer={{ ...customer }} />);
      expect(screen.getAllByRole("button", { name: "Not a customer" })).toHaveLength(1);
    }
    expect(document.querySelector("ol[aria-label]")).toBe(ol);
    expect(screen.getByRole("button", { name: "Not a customer" })).toBe(btn);
    expect(ol.scrollTop).toBe(40);
  });
  it("a message that only waits (the night) is plain grey, not red; a message that failed stays red", () => {
    const th = parseThread({
      lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, customer_check: "yes",
      items: [
        { direction: "out", id: M(6), at: "2026-11-13T03:00:00Z", text: "Late hello", status: "queued", reason: "quiet_hours", hold_reason: "quiet_hours", not_sent: { code: "quiet_hours", text: "x", next_step: null, action: "wait" } },
        { direction: "out", id: M(7), at: "2026-11-13T03:05:00Z", text: "Bad one", status: "failed", delivery: "failed", delivery_error: "other_error" },
      ],
    });
    show(th);
    const w = document.querySelector('[data-part="waits-note"]');
    expect(w).toHaveTextContent("It is waiting for the morning: this business sends no messages at night.");
    expect(w?.className).toMatch(/text-muted/);
    expect(w?.className).not.toMatch(/red/);
    expect(document.querySelector('[data-part="failed-note"]')?.className).toMatch(/text-red-text/);
  });
  it("'Goes today at 9 am' says the time once, no 'in the morning' (en); the other languages do not name the part of the day either", async () => {
    const { nightLine } = await import("../../whatsapp/night-line");
    const t = (k: string, v?: Record<string, string | number>) => (WNC[k] ?? k).replace("{time}", String(v?.time ?? ""));
    const soon = new Date(Date.now() + 3600_000).toISOString();
    const line = nightLine({ status: "queued", reason: null, goesAt: soon, holdReason: "quiet_hours" }, t);
    expect(line === null || !/morning/.test(line)).toBe(true);
    const raw = (await import("@/i18n/strings/app.json")).default as unknown as Record<string, Record<string, string>>;
    for (const k of ["wa.goes.today", "wa.goes.tomorrow"]) {
      expect(raw[k].en).not.toMatch(/morning/);
      expect(raw[k].te).not.toContain("ఉదయం");
      expect(raw[k].hi).not.toContain("सुबह");
      expect(raw[k].kn).not.toContain("ಬೆಳಿಗ್ಗೆ");
    }
  });
});
