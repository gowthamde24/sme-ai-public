import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";

const h = vi.hoisted(() => ({ approve: vi.fn(), read: vi.fn() }));
vi.mock("@/lib/api/outbox", async (orig) => ({ ...(await orig<typeof import("@/lib/api/outbox")>()), approveOutboxMessage: (...a: unknown[]) => h.approve(...a), getOutboxMessage: (...a: unknown[]) => h.read(...a) }));

import type { OutboxMessage } from "@/lib/api/outbox";
import { mayOnePress, sendIfPlain } from "./one-press";

const T = "11111111-1111-4111-8111-111111111111";
const ID = "33333333-3333-4333-8333-333333333333";
const msg = (over: Record<string, unknown>) => ({ id: ID, status: "needs_approval", reason: "auto_off", flags: [], source: "owner", model_flagged: false, uncertain: false, edited_at: null, ...over }) as unknown as OutboxMessage;
beforeEach(() => {
  h.approve.mockReset().mockResolvedValue({ message: msg({ status: "queued", reason: "owner_approved" }), dispatched: null });
  h.read.mockReset();
});

describe("one press sends a person's own words (planner + C1, 23 Dec)", () => {
  it("only a person's message that waits for nothing but an OK and has no flag at all", () => {
    expect(mayOnePress(msg({}))).toBe(true);
    expect(mayOnePress(msg({ reason: "category_other" }))).toBe(true);
  });
  it.each([
    ["a money flag", { flags: ["money"], reason: "money" }],
    ["a promise flag", { flags: ["commitment"], reason: "commitment" }],
    ["a complaint flag", { flags: ["complaint"], reason: "complaint" }],
    ["a flag with a plain reason", { flags: ["money"] }],
    ["flags missing", { flags: undefined }],
    ["flags not a list", { flags: "none" }],
    ["the model's doubt", { reason: "uncertain" }],
    ["the model flagged it", { reason: "model_flagged" }],
    ["model_flagged set with a plain reason", { model_flagged: true }],
    ["uncertain set with a plain reason", { uncertain: true }],
    ["the assistant wrote it", { source: "assistant" }],
    ["the source missing", { source: undefined }],
    ["edited after it was saved (recheck N7)", { edited_at: "2026-12-23T10:00:00Z" }],
    ["edited_at missing", { edited_at: undefined }],
    ["sending is off for the whole system", { reason: "switch_off" }],
    ["an unknown reason", { reason: "new_word" }],
    ["held for quiet hours", { status: "queued", reason: "quiet_hours" }],
    ["blocked (consent)", { status: "blocked", reason: "no_opt_in" }],
    ["blocked (stop)", { status: "blocked", reason: "stopped" }],
    ["already sent", { status: "sent", reason: "auto_allowed" }],
  ])("stays as it is: %s", async (_name, over) => {
    const m = msg(over);
    expect(mayOnePress(m)).toBe(false);
    expect(await sendIfPlain("tok", T, m)).toEqual({ message: m, note: null });
    expect(h.approve).not.toHaveBeenCalled();
  });
  it("a plain message is approved through the existing approve, on the same id", async () => {
    expect(await sendIfPlain("tok", T, msg({}))).toMatchObject({ message: { status: "queued", reason: "owner_approved" }, note: null });
    expect(h.approve).toHaveBeenCalledWith("tok", T, ID);
  });
  it("with a window check (a catalogue photo): closed, unknown or unreadable = it stays waiting; open = approved", async () => {
    const closed = msg({});
    expect(await sendIfPlain("tok", T, closed, { windowOpen: async () => false })).toEqual({ message: closed, note: "window_closed" }); // the real reason is said (recheck N5)
    for (const w of [async () => null, async () => Promise.reject(new Error("down"))]) {
      const m = msg({});
      expect(await sendIfPlain("tok", T, m, { windowOpen: w })).toEqual({ message: m, note: null });
    }
    expect(h.approve).not.toHaveBeenCalled();
    expect(await sendIfPlain("tok", T, msg({}), { windowOpen: async () => true })).toMatchObject({ message: { status: "queued" } });
  });
  it("a clear refusal (403) leaves it waiting; the second step says so", async () => {
    h.approve.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await sendIfPlain("tok", T, msg({}))).toMatchObject({ message: { status: "needs_approval" }, note: "mfa" });
    h.approve.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect(await sendIfPlain("tok", T, msg({}))).toMatchObject({ message: { status: "needs_approval" }, note: null });
    expect(h.read).not.toHaveBeenCalled();
  });
  it.each([new ApiRequestError(409, "outbox_state", "x"), new ApiRequestError(503, "api_unreachable", "x"), new Error("lost")])("any other failure (%s) may have taken effect: the message is read again and its real state said", async (e) => {
    h.approve.mockRejectedValueOnce(e);
    h.read.mockResolvedValueOnce(msg({ status: "sent", reason: "owner_approved" }));
    expect(await sendIfPlain("tok", T, msg({}))).toMatchObject({ message: { status: "sent" }, note: null });
    expect(h.read).toHaveBeenCalledWith("tok", T, ID);
  });
  it("the answer lost AND the read failing: unconfirmed, never 'waiting'", async () => {
    h.approve.mockRejectedValueOnce(new Error("lost"));
    h.read.mockRejectedValueOnce(new Error("down"));
    expect(await sendIfPlain("tok", T, msg({}))).toMatchObject({ note: "unconfirmed" });
  });
});
