import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: nav.refresh, push: nav.push }) }));
vi.mock("./LazyQueueComposer", async () => ({ QueueComposer: (await import("./QueueComposer")).QueueComposer }));

import { wordsFor } from "@/i18n/app-words";
import { parseQueuedMessage, type QueuedHello, type QueuedMessage, type QueueRefusal, type QueueResult } from "@/lib/api/chat-queue";
import { QUEUED_FIXTURES } from "@/lib/api/chat-queue.fixtures";
import { parseThread } from "@/lib/api/whatsapp";

import { Conversation, type ConversationProps } from "../Conversation";
import { forgetTyped } from "@/lib/chats/typed-store";
import { POLL_MS, type QueueActions } from "./QueueComposer";
import { firstShown, isEnded, viewOf } from "./queue-model";

/** The Chats composer queue (owner, 19 Nov 2026): the box is always there; a closed 24 hours queues the message and the hello goes first. */
const W = wordsFor("en", ["chats6.", "wa.", "outbox.reason.", "outbox.flag.", "apierr.", "dst.teach", "calls6.quote.", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "outcome.cat.", "ld.source."], ["dta.btn.working", "palette.close"]);
const BASE = "/app/tenants/11111111-1111-4111-8111-111111111111";
const L1 = "aaaaaaaa-aaaa-4aaa-8aaa-000000000001";
const M = (n: number) => `bbbbbbbb-bbbb-4bbb-8bbb-00000000000${n}`;
const THREAD_OPEN = parseThread({ lead_id: L1, name: "Ravi Kumar", display_name: "Ravi Kumar", stopped: false, whatsapp_consent: "granted", window_open: true, window_expires_at: null, next_before: null, items: [{ direction: "in", id: M(2), at: "2026-11-13T03:00:00Z", text: "Do you have red sarees?" }] });
const THREAD = { ...THREAD_OPEN, window_open: false };
const Q = (k: keyof typeof QUEUED_FIXTURES, over: Record<string, unknown> = {}): QueuedMessage => parseQueuedMessage({ ...QUEUED_FIXTURES[k], ...over });
const HELP = "You can write your own message only within 24 hours of the customer's last message. We'll send a short hello first; your message goes as soon as they reply.";

const acts = () => ({
  reply: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })),
  replyState: vi.fn(async () => ({ ok: true as const, data: "none" as const })),
  sendTemplate: vi.fn(async () => ({ ok: true as const, data: { status: "queued", reason: "" } })),
  markRead: vi.fn(async () => ({ ok: true as const, data: null })),
  approve: vi.fn(async () => ({ ok: true as const, message: "Sent." })),
  reject: vi.fn(async () => ({ ok: true as const, message: "Not sent." })),
  edit: vi.fn(async (_id: string, text: string) => ({ ok: true as const, message: "Words changed.", text })),
  setAssistant: vi.fn(async (on: boolean) => ({ ok: true as const, on })),
});
const ok = <T,>(data: T): QueueResult<T> => ({ ok: true, data });
const no = (refusal: QueueRefusal): QueueResult<never> => ({ ok: false, refusal });
const qa = (over: Partial<QueueActions> = {}): QueueActions => ({
  queue: vi.fn(async (_c: string, text: string) => ok(Q("waiting", { text }))),
  again: vi.fn(async () => ok(Q("waiting"))),
  cancel: vi.fn(async (id: string) => ok({ id, status: "cancelled" as const })),
  poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(null)),
  ...over,
});
const convo = (over: Partial<ConversationProps> = {}) => (
  <Conversation words={W} userId="u1" leadId={L1} name="Ravi Kumar" thread={THREAD} waiting={null} canDecide canReply assistantOn switchState="hidden" teach={null} actions={acts()} backHref={`${BASE}/chats`} cardHref={`${BASE}/chats/${L1}?card=1`} customerHref={`${BASE}/customers/${L1}`} source={null} now={Date.parse("2026-11-13T06:00:00Z")} queued={null} queue={qa()} {...over} />
);
const box = () => document.querySelector('[data-part="composer"] textarea') as HTMLTextAreaElement;
const status = () => document.querySelector('[data-part="queue-status"]') as HTMLElement;
const view = () => document.querySelector('[data-part="composer"]')?.getAttribute("data-view");
const typeIn = (v: string) => fireEvent.change(box(), { target: { value: v } });
const send = async () => act(async () => void fireEvent.click(document.querySelector('[data-part="queue-send"]') as HTMLElement));

beforeEach(() => {
  Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
});
afterEach(() => {
  cleanup();
  forgetTyped();
  vi.useRealTimers();
  nav.refresh.mockReset();
});

describe("the closed 24 hours: the box is always there", () => {
  it("WhatsApp is not connected: the box is closed and nothing is queued; words already typed stay", async () => {
    const q = qa();
    const { rerender } = render(convo({ queue: q, notConnected: true }));
    expect(box()).toBeDisabled();
    rerender(convo({ queue: q }));
    typeIn("Yes, we have it");
    rerender(convo({ queue: q, notConnected: true }));
    expect(box()).toHaveValue("Yes, we have it");
    expect(document.querySelector('[data-part="queue-send"]')).toBeDisabled();
    await send();
    expect(q.queue).not.toHaveBeenCalled();
  });
  it("shows the box, the help line EXACTLY, a Call instead button, and no template picker", () => {
    render(convo());
    expect(document.querySelectorAll('[data-part="composer"]')).toHaveLength(1); // the queue's box only, never also the old one
    expect(document.querySelectorAll("textarea")).toHaveLength(1);
    expect(box()).toBeInTheDocument();
    expect(box()).not.toBeDisabled();
    expect(document.querySelector('[data-part="queue-help"]')).toHaveTextContent(HELP);
    expect(document.querySelector('[data-part="queue-help"]')!.textContent).toBe(HELP);
    expect(screen.queryByRole("heading", { name: "Pick an approved template" })).toBeNull();
    expect(document.querySelector('[data-part="window-note"]')).toBeNull(); // the old English note is gone: the help line says it
    expect(document.querySelector('[data-view="idle"]')).not.toBeNull();
  });
  it("typing and Send QUEUES the message: client_id is a uuid, the status shows at once (optimistic), the old send is not used", async () => {
    const a = acts();
    const q = qa();
    render(convo({ actions: a, queue: q }));
    typeIn("Yes, we have red Kanchi silk.");
    await send();
    expect(q.queue).toHaveBeenCalledTimes(1);
    const [clientId, text] = (q.queue as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(clientId).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(text).toBe("Yes, we have red Kanchi silk.");
    expect(a.reply).not.toHaveBeenCalled();
    expect(a.sendTemplate).not.toHaveBeenCalled();
    expect(view()).toBe("waiting");
    expect(status()).toHaveTextContent("Will send when they reply");
    expect(status()).toHaveTextContent("We sent Ravi a short hello. Your message goes as soon as they reply.");
    expect(box()).toHaveValue("Yes, we have red Kanchi silk."); // the words stay in the (now locked) box
    expect(box()).toBeDisabled();
  });
  it("the status shows BEFORE the API answers (optimistic)", async () => {
    let release!: (r: QueueResult<QueuedMessage>) => void;
    const q = qa({ queue: vi.fn(() => new Promise<QueueResult<QueuedMessage>>((r) => (release = r))) });
    render(convo({ queue: q }));
    typeIn("Hello");
    await send();
    expect(view()).toBe("waiting");
    await act(async () => release(ok(Q("waiting", { text: "Hello" }))));
    expect(view()).toBe("waiting");
  });
  it("an open window sends the normal way (the old composer, queue never called)", async () => {
    const a = acts();
    const q = qa();
    render(convo({ thread: THREAD_OPEN, actions: a, queue: q }));
    expect(document.querySelector('[data-part="composer"]')).not.toHaveAttribute("data-mode", "queue");
    fireEvent.change(document.querySelector("textarea")!, { target: { value: "Hi Ravi" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(a.reply).toHaveBeenCalledWith(expect.any(String), "Hi Ravi", "en", true);
    expect(q.queue).not.toHaveBeenCalled();
  });
  it("Sales never asks for the one-press send (only the Owner and an Admin may approve)", async () => {
    const a = acts();
    render(convo({ thread: THREAD_OPEN, actions: a, canDecide: false }));
    fireEvent.change(document.querySelector("textarea")!, { target: { value: "Hi Ravi" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    expect(a.reply).toHaveBeenCalledWith(expect.any(String), "Hi Ravi", "en", false);
  });
  it("the flag off (nothing read) is the old behaviour: the template picker, no queue", () => {
    const TPL = [{ id: "77777777-7777-4777-8777-777777777771", name: "lead_ack", language: "en", purpose: "lead_ack", preview: "Hello Ravi, thank you.", variables: [] }];
    render(convo({ queued: undefined, queue: undefined, templates: TPL }));
    expect(screen.getByRole("heading", { name: "Pick an approved template" })).toBeInTheDocument();
    expect(document.querySelector('[data-mode="queue"]')).toBeNull();
    expect(document.querySelector('[data-part="window-note"]')).not.toBeNull();
  });
  it("a viewer (cannot reply) gets no composer at all", () => {
    render(convo({ canReply: false, canDecide: false }));
    expect(document.querySelector('[data-part="composer"]')).toBeNull();
  });
  it("Call instead is the normal call path: a link to the customer's page (where the call and its approval live)", () => {
    render(convo());
    const call = document.querySelector('[data-part="queue-call"]') as HTMLAnchorElement;
    expect(call).toHaveTextContent("Call instead");
    expect(call.getAttribute("href")).toBe(`${BASE}/customers/${L1}`);
  });
  it("Send is off for an empty box; the status area is always there (one reserved height)", () => {
    render(convo());
    expect(document.querySelector('[data-part="queue-send"]')).toBeDisabled();
    expect(status()).not.toBeNull();
  });
});

const OTHER = "a1b2c3d4-0000-4000-8000-000000000099";
describe("cancel", () => {
  it("Cancel is quiet: the box is back with the words, the API cancel is a POST for that id", async () => {
    const q = qa();
    render(convo({ queued: Q("waiting"), queue: q }));
    expect(view()).toBe("waiting");
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-cancel"]') as HTMLElement));
    expect(q.cancel).toHaveBeenCalledWith(QUEUED_FIXTURES.waiting.id);
    expect(view()).toBe("idle");
    expect(box()).toHaveValue(QUEUED_FIXTURES.waiting.text);
    expect(box()).not.toBeDisabled();
    expect(document.querySelector('[role="alert"]')).toBeNull();
  });
  const pressCancel = () => act(async () => void fireEvent.click(document.querySelector('[data-part="queue-cancel"]') as HTMLElement));
  const after = async (over: Partial<QueueActions>) => {
    const q = qa(over);
    render(convo({ queued: Q("waiting"), queue: q }));
    await pressCancel();
    return q;
  };
  const says = (m: QueuedMessage | null) => vi.fn(async () => ok<QueuedMessage | null | undefined>(m));
  it("it is cancelled only when the API says so: until then the message still waits on screen", async () => {
    let answer: (v: QueueResult<{ id: string; status: "cancelled" }>) => void = () => undefined;
    await after({ cancel: vi.fn(() => new Promise<QueueResult<{ id: string; status: "cancelled" }>>((r) => (answer = r))) });
    expect(view()).toBe("waiting");
    expect(status()).not.toHaveTextContent("Cancelled");
    expect(document.querySelector('[data-part="queue-cancel"]')).toBeDisabled();
    await act(async () => answer(ok({ id: QUEUED_FIXTURES.waiting.id, status: "cancelled" })));
    expect(view()).toBe("idle");
    expect(status()).toHaveTextContent("Cancelled. Your message was not sent.");
  });
  it("it is going right now: Sending…, never 'cancelled'", async () => {
    await after({ cancel: vi.fn(async () => no("not_waiting")), poll: says(Q("sending")) });
    expect(view()).toBe("sending");
    expect(status()).not.toHaveTextContent("Cancelled");
  });
  it("it already went: said plainly, the box is empty, the chat is read again", async () => {
    await after({ cancel: vi.fn(async () => no("not_waiting")), poll: says(Q("sent")) });
    expect(status()).toHaveTextContent("That message already went.");
    expect(box()).toHaveValue("");
    expect(nav.refresh).toHaveBeenCalled();
  });
  it.each(["expired", "failed"] as const)("it had ended (%s): that is what is shown", async (state) => {
    await after({ cancel: vi.fn(async () => no("not_waiting")), poll: says(Q(state)) });
    expect(view()).toBe(state);
  });
  it("the answer was lost but it WAS cancelled: the read says so", async () => {
    await after({ cancel: vi.fn().mockRejectedValue(new Error("lost")), poll: says(Q("cancelled")) });
    expect(view()).toBe("idle");
    expect(status()).toHaveTextContent("Cancelled.");
    expect(box()).toHaveValue(QUEUED_FIXTURES.waiting.text);
  });
  it.each([
    ["it still waits", says(Q("waiting"))],
    ["it cannot be read", vi.fn().mockRejectedValue(new Error("lost"))],
    ["the route answers nothing", says(null)],
  ] as const)("the cancel failed and %s: never 'cancelled', it says that it may still go, and Cancel can be pressed again", async (_n, poll) => {
    await after({ cancel: vi.fn(async () => no("not_available")), poll: poll as QueueActions["poll"] });
    expect(view()).toBe("waiting");
    expect(screen.getByRole("alert")).toHaveTextContent("We could not cancel it. It may still go when they reply.");
    expect(document.querySelector('[data-part="queue-cancel"]')).toBeEnabled();
  });
  it("an earlier 'Your message was sent' never stands after a real cancel (review of 7052042b)", async () => {
    vi.useFakeTimers();
    const answers = [Q("sent"), Q("waiting", { id: OTHER, text: "A second one" })];
    const q = qa({ poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(answers.shift() ?? null)) });
    render(convo({ queued: Q("waiting"), queue: q }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("sent");
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("waiting"); // queued on another device
    await pressCancel();
    expect(view()).toBe("idle");
    expect(status()).not.toHaveTextContent("Your message was sent");
    expect(status()).toHaveTextContent("Cancelled. Your message was not sent.");
    expect(box()).toHaveValue("A second one");
  });
  it("a later 5-second read that shows it cancelled does what Cancel does: the words are back, the warning is gone", async () => {
    vi.useFakeTimers();
    const answers: (QueuedMessage | null)[] = [Q("waiting"), Q("waiting"), Q("cancelled")];
    render(convo({ queued: Q("waiting"), queue: qa({ cancel: vi.fn().mockRejectedValue(new Error("lost")), poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(answers.shift() ?? Q("cancelled"))) }) }));
    await pressCancel();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not cancel it.");
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(screen.getByRole("alert")).toHaveTextContent("We could not cancel it."); // it still waits
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(view()).toBe("idle");
    expect(box()).toHaveValue(QUEUED_FIXTURES.waiting.text);
    expect(status()).toHaveTextContent("Cancelled. Your message was not sent.");
  });
  it("the warning goes when the state changes", async () => {
    vi.useFakeTimers();
    const answers: (QueuedMessage | null)[] = [Q("waiting"), Q("sending"), null, Q("cancelled", { id: OTHER })];
    render(convo({ queued: Q("waiting"), queue: qa({ cancel: vi.fn(async () => no("down")), poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(answers.shift() ?? null)) }) }));
    await pressCancel();
    expect(screen.getByRole("alert")).toBeInTheDocument();
    for (let i = 0; i < 3; i++) await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("idle");
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it.each(["waiting", "sent", "cancelled"] as const)("the read after a refusal shows ANOTHER message (%s): it is shown as it is, without a warning or a word about the old one", async (state) => {
    await after({ cancel: vi.fn(async () => no("not_waiting")), poll: says(Q(state, { id: OTHER, text: "Another one" })) });
    expect(screen.queryByRole("alert")).toBeNull();
    expect(status()).not.toHaveTextContent(/already went|Cancelled/);
    expect(view()).toBe(state === "waiting" ? "waiting" : "idle");
    if (state === "waiting") expect(box()).toHaveValue("Another one");
  });
  it("a 5-second read asked BEFORE the cancel and answered after it never brings the waiting message back", async () => {
    vi.useFakeTimers();
    let late: (v: QueueResult<QueuedMessage | null | undefined>) => void = () => undefined;
    render(convo({ queued: Q("waiting"), queue: qa({ poll: vi.fn(() => new Promise<QueueResult<QueuedMessage | null | undefined>>((r) => (late = r))) }) }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    await pressCancel();
    await act(async () => late(ok(Q("waiting"))));
    expect(view()).toBe("idle");
    expect(status()).toHaveTextContent("Cancelled.");
  });
});

describe("released, but held for a person's OK (the API says `failed` with the outbox's reason)", () => {
  it.each(["money", "commitment", "complaint", "model_flagged", "uncertain", "category_other", "auto_off", "not_confirmed"])("%s: Waiting for approval with the link, and never Try again (two messages could go)", (failure_code) => {
    render(convo({ queued: Q("failed", { failure_code }), queue: qa() }));
    expect(view()).toBe("held");
    expect(status()).toHaveTextContent("Waiting for approval");
    expect(status()).not.toHaveTextContent("Nothing was sent");
    expect(document.querySelector('[data-part="queue-retry"]')).toBeNull();
    expect(document.querySelector('[data-part="queue-send"]')).toBeDisabled();
    expect(screen.getByRole("link", { name: "Open approvals" })).toHaveAttribute("href", `${BASE}/outbox`);
  });
  it("Sales sees that it waits, without the link; a real failure keeps Try again", () => {
    render(convo({ queued: Q("failed", { failure_code: "money" }), queue: qa(), canDecide: false }));
    expect(status()).toHaveTextContent("Waiting for approval");
    expect(document.querySelector('[data-part="queue-approvals"]')).toBeNull();
    cleanup();
    render(convo({ queued: Q("failed", { failure_code: "send_failed" }), queue: qa() }));
    expect(view()).toBe("failed");
    expect(document.querySelector('[data-part="queue-retry"]')).not.toBeNull();
  });
});

describe("the states, from what the API says (polled every 5 seconds while the chat is open)", () => {
  it("waiting -> sending -> sent; the thread is read again when it went; the box is empty and a green 'Your message was sent' shows", async () => {
    vi.useFakeTimers();
    const answers: (QueuedMessage | null)[] = [Q("sending"), Q("sent")];
    const q = qa({ poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(answers.shift() ?? Q("sent"))) });
    render(convo({ queued: Q("waiting"), queue: q }));
    expect(status()).toHaveTextContent("Will send when they reply");
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("sending");
    expect(status()).toHaveTextContent("Sending…");
    expect(status()).toHaveTextContent("Ravi replied. Your message is going now.");
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("sent");
    expect(status()).toHaveTextContent("Your message was sent");
    expect(box()).toHaveValue("");
    expect(nav.refresh).toHaveBeenCalled();
  });
  it("night: the old 'replied_waiting_for_morning' word is shown as Sending… (a reply to the customer goes at once, day or night)", async () => {
    render(convo({ queued: Q("legacy_morning") }));
    expect(view()).toBe("sending");
    expect(status()).toHaveTextContent("Sending…");
    expect(document.body.textContent).not.toMatch(/9:00|9 am|morning/i);
  });
  it("it polls every 5 seconds, not while the page is hidden, and stops when the chat closes", async () => {
    vi.useFakeTimers();
    const q = qa();
    const { unmount } = render(convo({ queue: q }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS * 3)));
    expect(q.poll).toHaveBeenCalledTimes(3);
    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS * 3)));
    expect(q.poll).toHaveBeenCalledTimes(3);
    unmount();
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS * 3)));
    expect(q.poll).toHaveBeenCalledTimes(3);
  });
  it("a read that fails keeps what is on the screen", async () => {
    vi.useFakeTimers();
    const q = qa({ poll: vi.fn(async () => no("down")) });
    render(convo({ queued: Q("waiting"), queue: q }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("waiting");
  });
  it("failed: a plain sentence and Try again, which queues the same words again (a new client_id)", async () => {
    const q = qa();
    render(convo({ queued: Q("failed"), queue: q }));
    expect(view()).toBe("failed");
    expect(status()).toHaveTextContent("Not sent");
    expect(status()).toHaveTextContent("Your message did not go to Ravi. Nothing was sent.");
    expect(document.querySelector('[data-part="queue-call"]')).not.toBeNull();
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-retry"]') as HTMLElement));
    expect(q.queue).toHaveBeenCalledWith(expect.stringMatching(/^[0-9a-f-]{36}$/), QUEUED_FIXTURES.failed.text, null);
    expect(view()).toBe("waiting");
  });
  it("expired (7 days): 'They did not reply in 7 days. Your message was not sent.' with Call instead and Write again (the words come back to the box)", () => {
    render(convo({ queued: Q("expired") }));
    expect(view()).toBe("expired");
    expect(status()).toHaveTextContent("They did not reply in 7 days. Your message was not sent.");
    expect(document.querySelector('[data-part="queue-call"]')).not.toBeNull();
    fireEvent.click(document.querySelector('[data-part="queue-write-again"]') as HTMLElement);
    expect(view()).toBe("idle");
    expect(box()).toHaveValue(QUEUED_FIXTURES.expired.text);
    expect(box()).not.toBeDisabled();
  });
  it("STOP seen by the poll (cancelled + stopped_by_customer): not sent, NO Call instead, a link to the Do Not Call explanation", async () => {
    vi.useFakeTimers();
    const q = qa({ poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(Q("stopped"))) });
    render(convo({ queued: Q("waiting"), queue: q }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("stopped");
    expect(status()).toHaveTextContent("They asked us to stop. Your message was not sent.");
    expect(document.querySelector('[data-part="queue-call"]')).toBeNull();
    expect(document.querySelector('[data-part="queue-dnc"]')).toHaveAttribute("href", `${BASE}/do-not-call`);
    expect(document.querySelector('[data-part="queue-send"]')).toBeDisabled();
  });
});

describe("refusals at the send (the words stay in the box; nothing is lost)", () => {
  const sendWith = async (queue: QueueActions["queue"], extra: Partial<QueueActions> = {}, replied?: { status: string; reason: string }) => {
    const a = acts();
    if (replied) a.reply = vi.fn(async () => ({ ok: true as const, data: replied }));
    render(convo({ actions: a, queue: qa({ queue, ...extra }) }));
    typeIn("Please keep 2 for me");
    await send();
    return a;
  };
  it("409 stopped_by_customer: said plainly, never queued, no call", async () => {
    await sendWith(vi.fn(async () => no("stopped_by_customer")));
    expect(view()).toBe("stopped");
    expect(status()).toHaveTextContent("They asked us to stop. Your message was not sent.");
    expect(box()).toHaveValue("Please keep 2 for me");
    expect(document.querySelector('[data-part="queue-call"]')).toBeNull();
  });
  it("409 consent_required: the hello cannot go, said at once, Call instead, the words stay", async () => {
    await sendWith(vi.fn(async () => no("consent_required")));
    expect(view()).toBe("hello");
    expect(status()).toHaveTextContent("We can't send the hello yet, so your message can't go. You can call instead.");
    expect(document.querySelector('[data-part="queue-send"]')).toBeDisabled(); // (Send is off: Call instead is the action)
    expect(document.querySelector('[data-part="queue-call"]')).not.toBeNull();
    expect(box()).toHaveValue("Please keep 2 for me");
    expect(box()).not.toBeDisabled();
  });
  it.each([
    ["hello_not_approved", "We can't send the hello yet, so your message can't go. You can call instead."],
    ["marketing_blocked", "We can't send the hello to this customer now. You can call instead."],
  ] as const)("409 %s: said at once, Call instead, never 'Try again', the words stay", async (refusal, line) => {
    await sendWith(vi.fn(async () => no(refusal)));
    expect(view()).toBe("hello");
    expect(status()).toHaveTextContent(line);
    expect(status()).not.toHaveTextContent("Try again");
    expect(document.querySelector('[data-part="queue-send"]')).toBeDisabled();
    expect(document.querySelector('[data-part="queue-call"]')).not.toBeNull();
    expect(box()).toHaveValue("Please keep 2 for me");
  });
  it("continue_chat 'not_approved': the same at once, and the queued message is taken back (cancel)", async () => {
    const cancel = vi.fn(async (id: string) => ok({ id, status: "cancelled" as const }));
    await sendWith(vi.fn(async (_c: string, text: string) => ok(Q("hello_not_approved", { text }))), { cancel });
    expect(view()).toBe("hello");
    expect(status()).toHaveTextContent("We can't send the hello yet, so your message can't go. You can call instead.");
    expect(box()).toHaveValue("Please keep 2 for me");
    expect(cancel).toHaveBeenCalledWith(QUEUED_FIXTURES.hello_not_approved.id);
  });
  it("409 no_whatsapp is about the BUSINESS: not connected, with the link to connect it for the Owner and Admin", async () => {
    await sendWith(vi.fn(async () => no("no_whatsapp")));
    expect(screen.getByRole("alert")).toHaveTextContent("WhatsApp is not connected, so this was not sent.");
    expect(screen.getByRole("alert")).not.toHaveTextContent("customer has no");
    expect(screen.getByRole("link", { name: "Set up WhatsApp" })).toHaveAttribute("href", `${BASE}/integrations/whatsapp`);
    expect(box()).toHaveValue("Please keep 2 for me");
  });
  it("...and Sales, who cannot connect it, is told whom to ask, without a link", async () => {
    render(convo({ queue: qa({ queue: vi.fn(async () => no("no_whatsapp")) }), canDecide: false }));
    typeIn("Please keep 2 for me");
    await send();
    expect(screen.getByRole("alert")).toHaveTextContent("Ask the owner to connect it.");
    expect(document.querySelector('[data-part="queue-connect"]')).toBeNull();
  });
  it("a refusal without a reason of its own (no phone number on the contact is one) is another, neutral sentence", async () => {
    await sendWith(vi.fn(async () => no("cannot_go")));
    expect(screen.getByRole("alert")).toHaveTextContent("We can't send this to the customer on WhatsApp now. Your words are still in the box.");
    expect(document.querySelector('[data-part="queue-connect"]')).toBeNull();
    expect(box()).toHaveValue("Please keep 2 for me");
  });
  it("409 already_queued: the one that is there is shown", async () => {
    await sendWith(vi.fn(async () => no("already_queued")), { poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(Q("waiting", { text: "Earlier words" }))) });
    expect(view()).toBe("waiting");
    expect(box()).toHaveValue("Earlier words");
  });
  it("409 window_open (it opened meanwhile): the message goes the normal way, with one press for the Owner; 'sent' only when it was sent", async () => {
    const a = await sendWith(vi.fn(async () => no("window_open")), {}, { status: "sent", reason: "owner_approved" });
    expect(a.reply).toHaveBeenCalledWith(expect.any(String), "Please keep 2 for me", "en", true);
    expect(view()).toBe("sent");
    expect(box()).toHaveValue("");
  });
  it("recheck N3: a lost queue answer and a second press is the SAME message; an answer that came back makes the next one new", async () => {
    const queue = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValueOnce(no("daily_limit")).mockResolvedValue(no("daily_limit"));
    render(convo({ queue: qa({ queue }) }));
    typeIn("Please keep 2 for me");
    await send();
    await send();
    expect(queue.mock.calls[1][0]).toBe(queue.mock.calls[0][0]);
    await send();
    expect(queue.mock.calls[2][0]).not.toBe(queue.mock.calls[0][0]);
  });
  it("a lost queue answer, then the chat is drawn anew: Send is the SAME message", async () => {
    const queue = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue(ok(Q("waiting", { text: "Please keep 2 for me" })));
    const q = qa({ queue });
    render(convo({ queue: q }));
    typeIn("Please keep 2 for me");
    await send();
    cleanup();
    render(convo({ queue: q }));
    expect(box()).toHaveValue("Please keep 2 for me");
    await send();
    expect(queue.mock.calls[1]).toEqual(queue.mock.calls[0]);
  });
  describe("the other box sent these words and its answer was lost (review of #1731, M1)", () => {
    const WORDS = "Please keep 2 for me";
    const press = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Send reply" })));
    /** the queue took the words, the answer was lost, and the chat is drawn anew with the 24 hours open */
    const reopened = async (then: QueueResult<QueuedMessage> | "lost") => {
      const queue = vi.fn().mockRejectedValueOnce(new Error("lost"));
      if (then === "lost") queue.mockRejectedValue(new Error("lost"));
      else queue.mockResolvedValue(then);
      const q = qa({ queue });
      const actions = acts();
      render(convo({ queue: q, actions }));
      typeIn(WORDS);
      await send();
      cleanup();
      render(convo({ queue: q, queued: undefined, actions, thread: THREAD_OPEN }));
      expect(box()).toHaveValue(WORDS);
      await press();
      expect(queue.mock.calls[1]).toEqual(queue.mock.calls[0]); // asked with the SAME id
      return actions;
    };
    it.each(["sent", "sending", "waiting"] as const)("the queued one is %s: the normal box does not send it again", async (state) => {
      const actions = await reopened(ok(Q(state, { text: WORDS })));
      expect(actions.reply).not.toHaveBeenCalled();
      expect(box()).toHaveValue("");
      expect(screen.getByText(/did not send it twice/)).toBeInTheDocument();
    });
    it("it was never made: the words go normally, once", async () => {
      const actions = await reopened(no("window_open"));
      expect(actions.reply).toHaveBeenCalledTimes(1);
      expect(box()).toHaveValue("");
    });
    it.each([["the answer is lost again", "lost"], ["the API could not say", no("down")], ["not allowed", no("forbidden")]] as const)("%s: nothing is sent, it is said plainly, the words stay", async (_n, then) => {
      const actions = await reopened(then);
      expect(actions.reply).not.toHaveBeenCalled();
      expect(box()).toHaveValue(WORDS);
      expect(screen.getByRole("alert")).toHaveTextContent("We could not check if this message already went");
    });
    it("it was made but did not go: said first; the next press sends it", async () => {
      const actions = await reopened(ok(Q("failed", { text: WORDS })));
      expect(actions.reply).not.toHaveBeenCalled();
      expect(box()).toHaveValue(WORDS);
      expect(screen.getByRole("alert")).toHaveTextContent("The first time, this message did not go.");
      await press();
      expect(actions.reply).toHaveBeenCalledTimes(1);
    });
    it("other words are another message: nothing is asked", async () => {
      const queue = vi.fn().mockRejectedValue(new Error("lost"));
      const q = qa({ queue });
      const actions = acts();
      render(convo({ queue: q, actions }));
      typeIn(WORDS);
      await send();
      cleanup();
      render(convo({ queue: q, queued: undefined, actions, thread: THREAD_OPEN }));
      typeIn("Something else");
      await press();
      expect(queue).toHaveBeenCalledTimes(1);
      expect(actions.reply).toHaveBeenCalledTimes(1);
    });

    /** the reverse: the normal reply's answer was lost, then the 24 hours ended */
    const closed = async (state: "none" | "queued" | "needs_approval" | "sent" | "blocked" | "failed" | "lost") => {
      const reply = vi.fn().mockRejectedValue(new Error("lost"));
      const replyState = state === "lost" ? vi.fn().mockRejectedValue(new Error("lost")) : vi.fn(async () => ({ ok: true as const, data: state }));
      const actions = { ...acts(), reply, replyState };
      const q = qa();
      render(convo({ queue: q, queued: undefined, actions, thread: THREAD_OPEN }));
      typeIn(WORDS);
      await press();
      cleanup();
      render(convo({ queue: q, actions }));
      await send();
      expect(replyState).toHaveBeenCalledWith(reply.mock.calls[0][0]);
      return q;
    };
    it.each(["sent", "queued", "needs_approval"] as const)("the reply is %s: the same words are not queued", async (state) => {
      const q = await closed(state);
      expect(q.queue).not.toHaveBeenCalled();
      expect(box()).toHaveValue("");
      expect(status()).toHaveTextContent("did not send it twice");
      expect(screen.queryByText(/could not confirm/)).toBeNull(); // the older line is gone
    });
    it.each(["none", "blocked", "failed"] as const)("the reply is %s (it did not go): the words are queued", async (state) => {
      const q = await closed(state);
      expect(q.queue).toHaveBeenCalledTimes(1);
      expect(view()).toBe("waiting");
    });
    it("it cannot be told: nothing is queued, it is said plainly, the words stay", async () => {
      const q = await closed("lost");
      expect(q.queue).not.toHaveBeenCalled();
      expect(box()).toHaveValue(WORDS);
      expect(status()).toHaveTextContent("We could not check if this message already went");
    });
  });
  it("the API gives the queued message its OWN id: the 5-second read that shows these words waiting settles the lost answer", async () => {
    vi.useFakeTimers();
    const waiting = Q("waiting", { id: "cccccccc-cccc-4ccc-8ccc-000000000001", text: "Please keep 2 for me" });
    const q = qa({ queue: vi.fn().mockRejectedValue(new Error("lost")), poll: vi.fn(async () => ok<QueuedMessage | null | undefined>(waiting)) });
    const actions = acts();
    const { rerender } = render(convo({ queue: q, actions }));
    typeIn("Please keep 2 for me");
    await send();
    await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
    expect(view()).toBe("waiting");
    rerender(convo({ queue: q, queued: undefined, actions, thread: THREAD_OPEN })); // the customer answered
    expect(box()).toHaveValue("");
  });
  it("one copy for both boxes: words the queue sent are not left in the normal box when the 24 hours open again", async () => {
    const q = qa();
    const { rerender } = render(convo({ queue: q }));
    typeIn("Please keep 2 for me");
    rerender(convo({ queue: q, thread: THREAD_OPEN }));
    expect(box()).toHaveValue("Please keep 2 for me"); // unsent: it moves along
    rerender(convo({ queue: q }));
    await send();
    rerender(convo({ queue: q, thread: THREAD_OPEN }));
    expect(box()).toHaveValue("");
  });
  it("L1: emptying the box after a lost queue answer drops the id; the same words later are a new message", async () => {
    const queue = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue(no("daily_limit"));
    render(convo({ queue: qa({ queue }) }));
    typeIn("Please keep 2 for me");
    await send();
    typeIn("");
    typeIn("Please keep 2 for me");
    await send();
    expect(queue.mock.calls[1][0]).not.toBe(queue.mock.calls[0][0]);
  });
  it("L2: after a lost queue answer, the 5-second read showing that message (failed) makes Try again a NEW message", async () => {
    vi.useFakeTimers();
    try {
      const queue = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue(no("daily_limit"));
      const poll = vi.fn(async () => ok<QueuedMessage | null | undefined>(null));
      render(convo({ queue: qa({ queue, poll }) }));
      typeIn("Please keep 2 for me");
      await send();
      const first = queue.mock.calls[0][0] as string;
      poll.mockResolvedValue(ok<QueuedMessage | null | undefined>(Q("failed", { id: first, text: "Please keep 2 for me" })));
      await act(async () => void (await vi.advanceTimersByTimeAsync(POLL_MS)));
      await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-retry"]') as HTMLElement));
      expect(queue).toHaveBeenCalledTimes(2);
      expect(queue.mock.calls[1][0]).not.toBe(first);
    } finally {
      vi.useRealTimers();
    }
  });
  it("L2: Cancel, then sending the same words again, is a new message (never the cancelled one)", async () => {
    const queue = vi.fn().mockResolvedValueOnce(ok(Q("waiting", { text: "Please keep 2 for me" }))).mockResolvedValue(no("daily_limit"));
    const cancel = vi.fn(async (id: string) => ok({ id, status: "cancelled" as const }));
    render(convo({ queue: qa({ queue, cancel }) }));
    typeIn("Please keep 2 for me");
    await send();
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-cancel"]') as HTMLElement));
    await send();
    expect(queue.mock.calls[1][0]).not.toBe(queue.mock.calls[0][0]);
  });
  it("recheck N3: the normal send after a lost answer keeps its id; it is renewed once an answer came back", async () => {
    const a = acts();
    a.reply = vi.fn().mockRejectedValueOnce(new Error("lost")).mockResolvedValue({ ok: true as const, data: { status: "needs_approval", reason: "money" } });
    render(convo({ actions: a, queue: qa({ queue: vi.fn(async () => no("window_open")) }) }));
    typeIn("Please keep 2 for me");
    await send();
    expect(document.querySelector('[data-part="queue-line"]')).toHaveTextContent("We could not confirm it. Check the chat before sending again.");
    await send();
    expect((a.reply as ReturnType<typeof vi.fn>).mock.calls[1][0]).toBe((a.reply as ReturnType<typeof vi.fn>).mock.calls[0][0]);
  });
  it("recheck N7: an old status line goes when the person writes again", async () => {
    await sendWith(vi.fn(async () => no("window_open")), {}, { status: "needs_approval", reason: "money" });
    expect(document.querySelector('[data-part="queue-line"]')).not.toBeNull();
    typeIn("More words");
    expect(document.querySelector('[data-part="queue-line"]')).toBeNull();
  });
  it.each([
    [{ status: "needs_approval", reason: "money" }, "Waiting for the owner's OK before it is sent.", "status"],
    [{ status: "queued", reason: "quiet_hours" }, "Held until the morning because of quiet hours. It will go then.", "status"],
    [{ status: "blocked", reason: "stopped" }, /.+/, "alert"],
  ])("409 window_open and the normal send came to %j: says that, never 'sent' (review of #1716)", async (replied, sentence, role) => {
    await sendWith(vi.fn(async () => no("window_open")), {}, replied);
    expect(view()).not.toBe("sent");
    expect(document.querySelector('[data-part="queue-line"]')).toHaveTextContent(sentence);
    expect(document.querySelector('[data-part="queue-line"]')).toHaveAttribute("role", role);
  });
  it.each([
    ["daily_limit" as const, "Today's limit of messages is reached. Try tomorrow, or call instead."],
    ["no_whatsapp" as const, "WhatsApp is not connected, so this was not sent. Your words are still in the box."],
    ["forbidden" as const, "Your role cannot send messages."],
    ["down" as const, "That did not work. Your words are still in the box. Try again."],
  ])("%s: one plain sentence, the words stay", async (refusal, sentence) => {
    await sendWith(vi.fn(async () => no(refusal)));
    expect(screen.getByRole("alert")).toHaveTextContent(sentence);
    expect(box()).toHaveValue("Please keep 2 for me");
    expect(view()).toBe("idle");
  });
});

describe("the hello that goes first (the person's Send is its approval, so it is shown before)", () => {
  const HI = "Hi Ravi, you contacted the shop about sarees.\nReply here to continue.";
  const next = (needsApproval = false): QueuedHello => ({ next: { text: HI, needsApproval }, whyNot: null, last: null });
  const after = (last: QueuedHello["last"]): QueuedHello => ({ next: null, whyNot: "already", last });
  const card = () => document.querySelector('[data-part="queue-hello"]');
  const approvals = () => document.querySelector('[data-part="queue-approvals"]');
  it("is there in full before anything is typed, and gone once it was sent", async () => {
    render(convo({ hello: next(), queue: qa({ queue: vi.fn(async (_c: string, text: string) => ok({ ...Q("waiting", { text }), hello: after("sending") })) }) }));
    expect(card()!.textContent).toContain(HI);
    expect(card()).toHaveTextContent("This goes to Ravi first:");
    expect(card()).not.toHaveTextContent("needs an OK");
    typeIn("The blue one is in stock.");
    expect(card()!.textContent).toContain(HI);
    await send();
    expect(card()).toBeNull();
    expect(status()).toHaveTextContent("We sent Ravi a short hello.");
  });
  it("an older API says nothing about it: the help line as before, no empty card", () => {
    render(convo());
    expect(card()).toBeNull();
    expect(document.querySelector('[data-part="queue-help"]')!.textContent).toBe(HELP);
  });
  it("a hello that needs an OK says so before Send, and after it 'Waiting for approval' with the link, not 'We sent'", async () => {
    render(convo({ hello: next(true), queue: qa({ queue: vi.fn(async (_c: string, text: string) => ok({ ...Q("waiting", { text }), hello: after("needs_approval") })) }) }));
    expect(card()).toHaveTextContent("This hello needs an OK before it goes.");
    typeIn("The blue one is in stock.");
    await send();
    expect(status()).toHaveTextContent("Waiting for approval");
    expect(status()).not.toHaveTextContent("We sent");
    expect(approvals()).toHaveAttribute("href", `${BASE}/outbox`);
    expect(document.querySelector('[data-part="queue-cancel"]')).not.toBeNull();
  });
  it("Sales sees that it waits, without the link", () => {
    render(convo({ canDecide: false, queued: { ...Q("waiting"), hello: after("needs_approval") } }));
    expect(status()).toHaveTextContent("Waiting for approval");
    expect(approvals()).toBeNull();
  });
  it.each([
    ["scheduled" as const, "The short hello goes to Ravi in the morning."],
    ["sent" as const, "We sent Ravi a short hello."],
  ])("while the message waits, the hello is %s", (last, sentence) => {
    render(convo({ queued: { ...Q("waiting"), hello: after(last) } }));
    expect(status()).toHaveTextContent(sentence);
  });
  it.each([
    ["hello_not_approved" as const, null, "We can't send the hello yet"],
    ["marketing_blocked" as const, null, "We can't send the hello to this customer now."],
    ["stopped" as const, null, "They asked us to stop, so nothing can go to them."],
    ["consent" as const, null, "We can't send the hello yet"],
    ["daily_limit" as const, null, "Today's limit of messages is reached."],
    ["unavailable" as const, null, "We can't send the hello to this customer now."],
    ["already" as const, "sent" as const, "We already sent Ravi a short hello."],
    ["already" as const, "needs_approval" as const, "The hello to Ravi is waiting for approval."],
  ])("no hello would go (%s, %s): said before the person types; the box stays", (whyNot, last, sentence) => {
    render(convo({ hello: { next: null, whyNot, last } }));
    expect(document.querySelector('[data-part="queue-help"]')).toHaveTextContent(sentence);
    expect(card()).toBeNull();
    expect(box()).not.toBeDisabled();
  });
  it("the hello that stands above Send goes back with the press; one that was not shown does not (review of cbaff558)", async () => {
    const queue = vi.fn(async (_c: string, text: string) => ok({ ...Q("failed", { text }), hello: next() }));
    render(convo({ hello: next(), queue: qa({ queue }) }));
    typeIn("It is in stock.");
    await send();
    expect(queue).toHaveBeenLastCalledWith(expect.any(String), "It is in stock.", next().next!.text);
    expect(card()).toBeNull(); // "did not go": the card is not on this screen
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-retry"]') as HTMLElement));
    expect(queue).toHaveBeenLastCalledWith(expect.any(String), "It is in stock.", null);
  });
  it.each([
    ["cancelled" as const, "Cancelled. Your message was not sent, and the short hello does not go either."],
    ["sent" as const, "Cancelled. Your message was not sent. The short hello had already gone."],
    ["sending" as const, "Cancelled. Your message was not sent. The short hello had already gone."],
  ])("Cancel says what became of the hello (%s)", async (last, sentence) => {
    render(convo({ queued: { ...Q("waiting"), hello: after("scheduled") }, queue: qa({ poll: vi.fn(async () => ok<QueuedMessage | null | undefined>({ ...Q("cancelled"), hello: after(last) })) }) }));
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-cancel"]') as HTMLElement));
    expect(document.querySelector('[data-part="queue-line"]')).toHaveTextContent(sentence);
  });
  // 27 Dec 2026, seen live: WhatsApp refused the hello (131042), and the page said "We sent Ravi a short hello" and sent no new one
  const lost = (over: Partial<QueuedHello> = {}): QueuedHello => ({ ...next(), last: "failed", reason: "payment_needed", ...over });
  const NO_PAYMENT = "The short hello did not reach Ravi. WhatsApp did not deliver this: your WhatsApp account at Meta has no payment method. Add one in WhatsApp Manager, then try again.";
  const tryAgain = () => document.querySelector('[data-part="queue-hello-again"]') as HTMLButtonElement | null;
  const never = () => {
    expect(document.body).not.toHaveTextContent("We sent Ravi a short hello");
    expect(document.body).not.toHaveTextContent("had already gone");
    expect(document.body).not.toHaveTextContent("already sent Ravi");
  };
  it("the last hello did not arrive: said before Send with the reason, and Send tries again with the hello that is shown", async () => {
    const queue = vi.fn(async (_c: string, text: string) => ok({ ...Q("waiting", { text }), hello: after("sending") }));
    render(convo({ hello: lost(), queue: qa({ queue }) }));
    expect(document.querySelector('[data-part="queue-help"]')!.textContent).toBe(`${NO_PAYMENT} Press "Send reply" to try again.`);
    expect(card()!.textContent).toContain(HI);
    never();
    typeIn("It is in stock.");
    await send();
    expect(queue).toHaveBeenCalledWith(expect.any(String), "It is in stock.", HI);
    expect(status()).not.toHaveTextContent("did not reach");
  });
  it("a message that waits already: 'Try again' sends a new hello for it, the words stay", async () => {
    const again = vi.fn(async () => ok({ ...Q("waiting"), hello: after("sending") }));
    const q = qa({ again });
    render(convo({ queued: { ...Q("waiting"), hello: lost() }, queue: q }));
    expect(status()).toHaveTextContent(`${NO_PAYMENT} Your message still waits here.`);
    expect(card()!.textContent).toContain(HI);
    never();
    expect(tryAgain()!.tagName).toBe("BUTTON");
    expect(tryAgain()).toHaveTextContent("Try again");
    const words = box().value;
    await act(async () => void fireEvent.click(tryAgain()!));
    expect(again).toHaveBeenCalledWith(Q("waiting").id, HI);
    expect(q.queue).not.toHaveBeenCalled();
    expect(q.cancel).not.toHaveBeenCalled();
    expect(box()).toHaveValue(words);
    expect(view()).toBe("waiting");
    expect(status()).not.toHaveTextContent("did not reach");
    expect(tryAgain()).toBeNull();
  });
  it("'Try again' refused: the read says why, or the refusal does; nothing is claimed", async () => {
    const { unmount } = render(convo({ queued: { ...Q("waiting"), hello: lost() }, queue: qa({ again: vi.fn(async () => no("daily_limit")), poll: vi.fn(async () => ok<QueuedMessage | null | undefined>({ ...Q("waiting"), hello: lost({ next: null, whyNot: "daily_limit", triesUsed: true }) })) }) }));
    await act(async () => void fireEvent.click(tryAgain()!));
    expect(status()).toHaveTextContent("Three short hellos did not reach Ravi, so no more go today. Call instead, or try tomorrow.");
    expect(tryAgain()).toBeNull();
    never();
    unmount();
    render(convo({ queued: { ...Q("waiting"), hello: lost() }, queue: qa({ again: vi.fn().mockRejectedValue(new Error("lost")), poll: vi.fn().mockRejectedValue(new Error("lost")) }) }));
    await act(async () => void fireEvent.click(tryAgain()!));
    expect(document.querySelector('[data-part="queue-error"]')).toHaveTextContent("That did not work.");
    expect(tryAgain()).not.toBeDisabled();
  });
  it("the customer wrote meanwhile: the message goes, no hello", async () => {
    render(convo({ queued: { ...Q("waiting"), hello: lost() }, queue: qa({ again: vi.fn(async () => no("window_open")), poll: vi.fn(async () => ok<QueuedMessage | null | undefined>({ ...Q("waiting"), status: "sending" })) }) }));
    await act(async () => void fireEvent.click(tryAgain()!));
    expect(view()).toBe("sending");
    expect(document.querySelector('[data-part="queue-error"]')).toBeNull();
  });
  it.each(["queued", "idle"] as const)("nobody knows whether it went (a time-out): neither 'sent' nor 'did not reach', and no second one (%s)", (where) => {
    const unsure: QueuedHello = { next: null, whyNot: "already", last: "failed", reason: "timeout" };
    render(convo(where === "queued" ? { queued: { ...Q("waiting"), hello: unsure } } : { hello: unsure }));
    expect(status()).toHaveTextContent("We do not know whether the short hello reached Ravi.");
    expect(status()).not.toHaveTextContent("did not reach");
    expect(tryAgain()).toBeNull();
    never();
  });
  it("a reason this screen does not know, or none: the sentence without it", () => {
    render(convo({ hello: lost({ reason: "a_new_word" }) }));
    expect(document.querySelector('[data-part="queue-help"]')!.textContent).toBe('The short hello did not reach Ravi. Press "Send reply" to try again.');
  });
  it("Cancel after a lost hello never says that it had gone", async () => {
    render(convo({ queued: { ...Q("waiting"), hello: lost() }, queue: qa({ poll: vi.fn(async () => ok<QueuedMessage | null | undefined>({ ...Q("cancelled"), hello: lost() })) }) }));
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-cancel"]') as HTMLElement));
    expect(document.querySelector('[data-part="queue-line"]')!.textContent).toBe("Cancelled. Your message was not sent. The short hello did not reach Ravi.");
    expect(document.querySelector('[data-part="queue-help"]')).toHaveTextContent('Press "Send reply" to try again.');
    never();
  });
  it("a hello that was rejected in the approvals: the message still waits, with Cancel and Call, and no approvals link", async () => {
    render(convo({ queued: { ...Q("waiting"), hello: after("cancelled") } }));
    expect(status()).toHaveTextContent("The hello was not approved, so Ravi got nothing. Your message still waits: it goes if they write to you. Press Cancel to stop it.");
    expect(status()).toHaveTextContent("Will send when they reply");
    expect(status()).not.toHaveTextContent("Not sent");
    expect(status()).not.toHaveTextContent("We sent");
    expect(document.querySelector('[data-part="queue-cancel"]')).not.toBeNull();
    expect(document.querySelector('[data-part="queue-call"]')).not.toBeNull();
    expect(document.querySelector('[data-part="queue-approvals"]')).toBeNull();
  });
  it("the rejected hello of an earlier message says nothing about a new one", async () => {
    render(convo({ hello: { ...next(), last: "cancelled" }, queue: qa({ queue: vi.fn(() => new Promise<never>(() => undefined)) }) }));
    typeIn("It is in stock.");
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-send"]') as HTMLElement));
    expect(view()).toBe("waiting");
    expect(status()).not.toHaveTextContent("not approved");
  });
  it("the hello carries the language of its own words", () => {
    render(convo({ hello: { next: { text: HI, language: "te", needsApproval: false }, whyNot: null, last: null } }));
    expect(card()!.querySelector('[lang="te"]')!.textContent).toBe(HI);
  });
  it("Cancel, and the read does not come: nothing is said about the hello, and no old promise stays", async () => {
    render(convo({ queued: { ...Q("waiting"), hello: after("scheduled") }, queue: qa({ poll: vi.fn().mockRejectedValue(new Error("lost")) }) }));
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-cancel"]') as HTMLElement));
    expect(document.querySelector('[data-part="queue-line"]')!.textContent).toBe("Cancelled. Your message was not sent.");
    expect(status()).not.toHaveTextContent("in the morning");
  });
  it("after a Cancel the page does not promise a second hello", async () => {
    render(convo({ hello: next(), queued: { ...Q("waiting"), hello: after("sent") } }));
    await act(async () => void fireEvent.click(document.querySelector('[data-part="queue-cancel"]') as HTMLElement));
    expect(card()).toBeNull();
    expect(document.querySelector('[data-part="queue-help"]')).toHaveTextContent("We already sent Ravi a short hello.");
  });
});

describe("the model", () => {
  it("ended ones (sent, cancelled by the person) are not shown again after a reload; a STOP stays", () => {
    expect(isEnded(Q("sent"))).toBe(true);
    expect(isEnded(Q("cancelled"))).toBe(true);
    expect(isEnded(Q("stopped"))).toBe(false);
    expect(firstShown(Q("sent"))).toBeNull();
    expect(firstShown(Q("failed"))?.status).toBe("failed");
    expect(viewOf(Q("sent"), null)).toBe("idle");
    expect(viewOf(Q("sent"), "sent")).toBe("sent");
  });
});

describe("words: every sentence of this state is a key, in each language (no English note above a Telugu button)", () => {
  it("Telugu: the help line, the buttons and the status are all Telugu", () => {
    const te = wordsFor("te", ["chats6.", "wa.", "today.lang."], ["dta.btn.working"]);
    render(convo({ words: te }));
    expect(document.querySelector('[data-part="queue-help"]')!.textContent).toBe(te["chats6.q.help"]);
    expect(te["chats6.q.help"]).toMatch(/[ఀ-౿]/);
    expect(document.querySelector('[data-part="queue-call"]')!.textContent).toBe(te["chats6.q.call"]);
    expect(te["chats6.q.call"]).toMatch(/[ఀ-౿]/);
  });
  it("all the queue keys exist in te, hi and kn with the same {name} placeholder as English", async () => {
    const all = Object.keys(W).filter((k) => k.startsWith("chats6.q."));
    expect(all.length).toBeGreaterThanOrEqual(25);
    for (const lang of ["te", "hi", "kn"] as const) {
      const w = wordsFor(lang, ["chats6.q."]);
      for (const k of all) {
        expect(w[k], `${lang} ${k}`).toBeTruthy();
        expect(/\{name\}/.test(w[k]), `${lang} ${k} placeholder`).toBe(/\{name\}/.test(W[k]));
      }
    }
  });
});
