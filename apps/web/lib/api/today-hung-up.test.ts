import { afterEach, describe, expect, it, vi } from "vitest";

import { parseCallBack, parseHungUp } from "@/lib/calls/call-back";

import { parseToday } from "./today";

const ID = "11111111-1111-4111-8111-111111111111";
const item = { kind: "hung_up", id: ID, customer: "A caller", city: null, agent: "followup_desk", summary: "A caller hung up after 8 seconds.", ref: "hung_up|8|2", at: "2026-12-25T10:00:00Z", amount_paise: null, target: { type: "phone_call", id: ID }, call_back: { phone: "+919876543210", on_do_not_call: false, expires_at: "2027-01-01T10:00:00Z", why: "hung_up" } };
const today = { cards: { waiting: 1, money_held_paise: 0, orders_open: 0 }, needs_you: [item], recent: [] };

describe("a caller who hung up (HUNG_UP_CALL_BACK)", () => {
  afterEach(() => vi.unstubAllEnvs());
  it("off: the item is left out and not counted, no generic row either", () => {
    vi.stubEnv("HUNG_UP_CALL_BACK", "");
    expect(parseToday(today)).toMatchObject({ needs_you: [], skipped: 1 });
  });
  it("on: the item with its number", () => {
    vi.stubEnv("HUNG_UP_CALL_BACK", "1");
    const out = parseToday(today);
    expect(out.skipped).toBe(0);
    expect(out.needs_you[0]).toMatchObject({ kind: "hung_up", ref: "hung_up|8|2", callBack: { phone: "+919876543210", hungUp: true } });
  });
  it("reads why, how long and how often; anything else is not guessed", () => {
    expect(parseHungUp("hung_up|8|2")).toEqual({ through: true, seconds: 8, calls: 2 });
    expect(parseHungUp("not_through|0|1")).toEqual({ through: false, seconds: 1, calls: 1 });
    for (const bad of [undefined, "", "hung_up", "other|1|1", "hung_up|x|1"]) expect(parseHungUp(bad)).toBeNull();
    expect(parseCallBack({ phone: "+919876543210", on_do_not_call: false, expires_at: "2027-01-01T10:00:00Z", why: null })).toEqual({ phone: "+919876543210", onDoNotCall: false, expiresAt: "2027-01-01T10:00:00Z" });
  });
});
