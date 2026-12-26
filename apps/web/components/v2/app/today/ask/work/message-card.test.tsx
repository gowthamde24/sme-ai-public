import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";

import { forgetUndoneMessages } from "./MessageCard";

import { appDict } from "@/i18n/app";
import { fixtureTransport, type WorkTransport } from "@/lib/assistant-work/client";
import { parseWorkCard } from "@/lib/assistant-work/types";

import { makeT } from "../../../words";
import { WorkCards } from "./WorkCards";
import type { WorkEnv } from "./work-env";
import { createWorkStore } from "./work-store";

beforeAll(async () => void (await import("@/lib/assistant-work/fixture-transport")));
afterEach(() => {
  cleanup();
  forgetUndoneMessages();
});

const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("bv.")));
const BASE = "/app/tenants/c029cba3-d2f8-4923-8c5a-630852797fd3";
const M = "b4000000-0000-4000-8000-000000000001";
const json = (over: Record<string, unknown> = {}) => ({ kind: "message", id: "b4000000-0000-4000-8000-0000000000aa", message_id: M, recipient: { name: "Kalyani" }, text: "Hi Kalyani, how are you?", state: "queued", undo: { until: new Date(Date.now() + 30_000).toISOString() }, manual_reason: null, delivery: null, ...over });
function draw(card: unknown, transport: WorkTransport = fixtureTransport({ delay: 0 })) {
  const parsed = parseWorkCard(card, BASE);
  if (!parsed) throw new Error("does not parse");
  const env: WorkEnv = { t: makeT(WORDS), role: "owner", transport, store: createWorkStore(), onChange: () => undefined, base: BASE };
  return render(<WorkCards cards={[parsed]} env={env} />);
}
const line = () => document.querySelector('[data-work="message-line"]')?.textContent ?? "";

describe("the message card (the assistant sent it on the owner's own words)", () => {
  it("reads the contract's shape and nothing else", () => {
    expect(parseWorkCard(json(), BASE)).toMatchObject({ kind: "message", recipient: "Kalyani", state: "queued", messageId: M });
    expect(parseWorkCard(json({ state: "manual", message_id: null, manual_reason: "test_recipient_only", undo: null }), BASE)).toMatchObject({ state: "manual", messageId: null, manualReason: "test_recipient_only", undoUntil: null });
    expect(parseWorkCard(json({ state: "teleported" }), BASE)).toBeNull();
    expect(parseWorkCard(json({ recipient: {} }), BASE)).toBeNull();
    expect(parseWorkCard(json({ message_id: "nope" }), BASE)).toBeNull();
    expect(parseWorkCard(json({ state: "failed", undo: { until: new Date(Date.now() + 30_000).toISOString() } }), BASE)).toMatchObject({ undoUntil: null }); // a failed message has nothing to take back
  });

  it("while held: the words, who, the seconds left and Undo; it never says 'Sent' yet", () => {
    draw(json());
    expect(screen.getByLabelText("Message to Kalyani")).toBeTruthy();
    expect(document.querySelector('[data-work="message-text"]')?.textContent).toBe("Hi Kalyani, how are you?");
    expect(line()).toMatch(/^Sending to Kalyani in (29|30) s$/);
    expect(screen.getByRole("button", { name: "Undo" })).toBeTruthy();
    expect(document.body.textContent).not.toContain("Sent to Kalyani");
  });

  it("Undo takes it back and says nothing was sent", async () => {
    draw(json());
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Undo" })));
    await waitFor(() => expect(line()).toBe("Cancelled. Nothing was sent to Kalyani."));
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("the same message drawn in two places (the floating assistant and Today): undone in one, the other stops offering Undo at once", async () => {
    const card = parseWorkCard(json(), BASE);
    if (!card) throw new Error("does not parse");
    const env = (): WorkEnv => ({ t: makeT(WORDS), role: "owner", transport: fixtureTransport({ delay: 0 }), store: createWorkStore(), onChange: () => undefined, base: BASE });
    const first = render(<WorkCards cards={[card]} env={env()} />);
    const second = render(<WorkCards cards={[card]} env={env()} />);
    expect(second.container.querySelector('[data-work="message-undo"]')).not.toBeNull();
    await act(async () => void fireEvent.click(first.container.querySelector('[data-work="message-undo"]')!));
    await waitFor(() => expect(first.container.querySelector('[data-work="message-line"]')?.textContent).toBe("Cancelled. Nothing was sent to Kalyani."));
    expect(second.container.querySelector('[data-work="message-line"]')?.textContent).toBe("Cancelled. Nothing was sent to Kalyani.");
    expect(second.container.querySelector('[data-work="message-undo"]')).toBeNull();
  });

  it("Undo too late says it is already on its way", async () => {
    const real = fixtureTransport({ delay: 0 });
    draw(json(), { ...real, messageUndo: async () => ({ ok: false as const, error: "late" as const }) });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Undo" })));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe("It is already on its way, so it cannot be taken back."));
  });

  it("after the hold the outbox is asked: sent, then delivered", async () => {
    draw(json({ undo: { until: new Date(Date.now() - 1000).toISOString() } }));
    expect(line()).toBe("On its way to Kalyani");
    await waitFor(() => expect(line()).toContain("Sent to Kalyani"));
  });

  it("a message with no hold that is already sent says so", () => {
    draw(json({ state: "sent", undo: null, delivery: "delivered" }));
    expect(line()).toBe("Sent to KalyaniDelivered");
  });

  it("failed says so in red words, with no Undo", () => {
    draw(json({ state: "failed", undo: null }));
    expect(line()).toBe("It could not be sent to Kalyani.");
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("manual (outside the WhatsApp test fence): nothing was sent, said in one line; 'Open in your WhatsApp' only when there is an approved copy, through the outbox redirect (no number here)", () => {
    const { unmount } = draw(json({ state: "manual", manual_reason: "test_recipient_only", undo: null, message_id: null }));
    expect(line()).toBe("WhatsApp can only reach your test numbers right now, so nothing was sent.");
    expect(document.querySelector('[data-work="message-open"]')).toBeNull();
    unmount();
    draw(json({ state: "manual", manual_reason: "test_recipient_only", undo: null }));
    expect(document.querySelector('[data-work="message-open"]')?.getAttribute("href")).toBe(`${BASE}/outbox/${M}/whatsapp`);
    expect(document.body.textContent).not.toMatch(/\+?\d{10}/);
  });
});

describe("the night and Send now (C1, 25 Dec 2026)", () => {
  const night = (goes: string) => json({ goes_at: goes, undo: { until: new Date(Date.now() + 30_000).toISOString() } });
  const t0 = Date.now();
  it("a message waiting for the morning says when it goes, in India time, with Undo and no countdown or Send now", async () => {
    const { whenInIndia } = await import("./MessageCard");
    const goes = new Date(t0 + 6 * 3600_000).toISOString();
    draw(night(goes));
    const w = whenInIndia(goes, Date.now());
    expect(line()).toBe(`No messages go out at night. This one goes to Kalyani ${w.day} at ${w.time}.`);
    expect(screen.getByRole("button", { name: "Undo" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send now" })).toBeNull();
    expect(line()).not.toMatch(/On its way|\d+ s/);
  });
  it("today or tomorrow, in India: 9:00 the next day says tomorrow; later the same day says today", async () => {
    const { whenInIndia } = await import("./MessageCard");
    const now = Date.parse("2026-12-25T17:00:00Z"); // 22:30 in India
    expect(whenInIndia("2026-12-26T03:30:00Z", now)).toEqual({ day: "tomorrow", time: "9 am" });
    expect(whenInIndia("2026-12-26T03:30:00Z", Date.parse("2026-12-25T19:00:00Z"))).toEqual({ day: "today", time: "9 am" }); // 12:30 am in India
  });
  it("quiet hours without a time: waits for the morning, then goes by itself", () => {
    draw(json({ reason: "quiet_hours", undo: null }));
    expect(line()).toBe("Waits for the morning, then goes to Kalyani by itself.");
  });
  it("Send now during the hold: sent says so; an API without the route hides the button", async () => {
    const base = fixtureTransport({ delay: 0 });
    let calls = 0;
    const t: WorkTransport = { ...base, messageSendNow: async () => (calls++, { ok: true, result: "sent", goesAt: null }) };
    draw(json(), t);
    fireEvent.click(screen.getByRole("button", { name: "Send now" }));
    await waitFor(() => expect(line()).toMatch(/Sent/));
    expect(calls).toBe(1);
    cleanup();
    const missing: WorkTransport = { ...base, messageSendNow: async () => ({ ok: false, error: "missing" }) };
    draw(json(), missing);
    fireEvent.click(screen.getByRole("button", { name: "Send now" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Send now" })).toBeNull());
  });
  it("Send now at night: the answer 'waiting' shows when it goes", async () => {
    const goes = new Date(t0 + 8 * 3600_000).toISOString();
    const t: WorkTransport = { ...fixtureTransport({ delay: 0 }), messageSendNow: async () => ({ ok: true, result: "waiting", goesAt: goes }) };
    draw(json(), t);
    fireEvent.click(screen.getByRole("button", { name: "Send now" }));
    await waitFor(() => expect(line()).toMatch(/goes to Kalyani (today|tomorrow) at/));
  });
});

describe("hold_reason (C1, 25 Dec 2026): window_closed does not go by itself", () => {
  const until = () => new Date(Date.now() + 30_000).toISOString();
  it("quiet_hours by the new word still says it goes by itself; an unknown word promises nothing", () => {
    draw(json({ hold_reason: "quiet_hours", undo: null }));
    expect(line()).toBe("Waits for the morning, then goes to Kalyani by itself.");
    cleanup();
    draw(json({ hold_reason: "something_new", undo: null }));
    expect(line()).not.toMatch(/by itself|morning/);
  });
  it("window_closed during the hold: the sentence with 'Press Send now', and the button is there", () => {
    draw(json({ hold_reason: "window_closed", undo: { until: until() } }));
    expect(line()).toBe("WhatsApp won't allow this message to Kalyani in the morning, because the customer last wrote more than 24 hours ago. Press Send now, or write from your phone.");
    expect(screen.getByRole("button", { name: "Send now" })).toBeTruthy();
  });
  it("window_closed with no button (after the hold, or already failed): no 'Press Send now'", () => {
    draw(json({ hold_reason: "window_closed", undo: null }));
    expect(line()).toBe("WhatsApp won't allow this message to Kalyani in the morning, because the customer last wrote more than 24 hours ago. Write from your phone.");
    expect(screen.queryByRole("button", { name: "Send now" })).toBeNull();
    cleanup();
    draw(json({ state: "failed", hold_reason: "window_closed", undo: null }));
    expect(line()).toMatch(/Write from your phone\.$/);
  });
  it("Send now answers 'waiting' with no time (the billing stop): it says so and promises no time", async () => {
    const t: WorkTransport = { ...fixtureTransport({ delay: 0 }), messageSendNow: async () => ({ ok: true, result: "waiting", goesAt: null }) };
    draw(json(), t);
    fireEvent.click(screen.getByRole("button", { name: "Send now" }));
    expect(await screen.findByText("This message is waiting and has not gone yet.")).toBeTruthy();
  });
});
