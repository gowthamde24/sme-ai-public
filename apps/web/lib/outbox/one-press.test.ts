import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";

const h = vi.hoisted(() => ({ approve: vi.fn() }));
vi.mock("@/lib/api/outbox", async (orig) => ({ ...(await orig<typeof import("@/lib/api/outbox")>()), approveOutboxMessage: (...a: unknown[]) => h.approve(...a) }));

import type { OutboxMessage } from "@/lib/api/outbox";
import { mayOnePress, sendIfPlain } from "./one-press";

const T = "11111111-1111-4111-8111-111111111111";
const msg = (over: Record<string, unknown>) => ({ id: "33333333-3333-4333-8333-333333333333", status: "needs_approval", reason: "auto_off", flags: [], ...over }) as unknown as OutboxMessage;
beforeEach(() => h.approve.mockReset().mockResolvedValue({ message: msg({ status: "queued", reason: "owner_approved" }), dispatched: null }));

describe("one press sends a person's own words (planner + C1, 23 Dec)", () => {
  it("only a message that waits for nothing but a person's OK and has no flag at all", () => {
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
    ["sending is off for the whole system", { reason: "switch_off" }],
    ["an unknown reason", { reason: "new_word" }],
    ["held for quiet hours", { status: "queued", reason: "quiet_hours" }],
    ["blocked (consent)", { status: "blocked", reason: "no_opt_in" }],
    ["blocked (stop)", { status: "blocked", reason: "stopped" }],
    ["already sent", { status: "sent", reason: "auto_allowed" }],
  ])("stays as it is: %s", async (_name, over) => {
    const m = msg(over);
    expect(mayOnePress(m)).toBe(false);
    expect(await sendIfPlain("tok", T, m)).toBe(m);
    expect(h.approve).not.toHaveBeenCalled();
  });
  it("a plain message is approved through the existing approve, on the same id", async () => {
    expect(await sendIfPlain("tok", T, msg({}))).toMatchObject({ status: "queued", reason: "owner_approved" });
    expect(h.approve).toHaveBeenCalledWith("tok", T, "33333333-3333-4333-8333-333333333333");
  });
  it.each([new ApiRequestError(403, "mfa_required", "x"), new ApiRequestError(403, "forbidden", "x"), new ApiRequestError(409, "outbox_state", "x"), new Error("down")])("a refused approve leaves it waiting (%s)", async (e) => {
    h.approve.mockRejectedValueOnce(e);
    const m = msg({});
    expect(await sendIfPlain("tok", T, m)).toBe(m);
  });
});
