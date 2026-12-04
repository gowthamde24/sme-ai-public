import { describe, expect, it } from "vitest";

import { checkLimitsPut, tighter } from "./put";

describe("what the Limits page may send to PUT /limits (tighten-only; C1's activity-limits.md section 4)", () => {
  it("a switch can only be switched OFF: `true` (or anything else) is refused whole", () => {
    expect(checkLimitsPut({ workspace_on: false })).toEqual({ ok: true, body: { workspace_on: false } });
    for (const k of ["workspace_on", "messages_alone", "call_prices", "call_visits", "call_media", "call_dues"]) {
      expect(checkLimitsPut({ [k]: false }).ok).toBe(true);
      for (const bad of [true, "false", 0, null]) expect(checkLimitsPut({ [k]: bad }).ok).toBe(false);
    }
  });
  it("numbers keep to their own ranges: daily messages 1..20, discount 0..50, a big-order amount a whole number of paise", () => {
    expect(checkLimitsPut({ message_daily_limit: 2 }).ok).toBe(true);
    for (const bad of [0, 21, 1.5, "3", -1]) expect(checkLimitsPut({ message_daily_limit: bad }).ok).toBe(false);
    expect(checkLimitsPut({ call_discount_percent: 0 }).ok).toBe(true);
    for (const bad of [51, -1, 2.5]) expect(checkLimitsPut({ call_discount_percent: bad }).ok).toBe(false);
    expect(checkLimitsPut({ call_big_order_paise: 1_000_000 }).ok).toBe(true);
    for (const bad of [-1, 1.5, "100", 10 ** 13]) expect(checkLimitsPut({ call_big_order_paise: bad }).ok).toBe(false);
  });
  it("quiet hours start 19..23 and end 7..10 (the tighter side); anything else is refused", () => {
    expect(checkLimitsPut({ message_quiet_hours: { start_hour: 20, end_hour: 10 } }).ok).toBe(true);
    for (const bad of [{ start_hour: 18, end_hour: 9 }, { start_hour: 24, end_hour: 9 }, { start_hour: 21, end_hour: 6 }, { start_hour: 21, end_hour: 11 }, { start_hour: 21 }, { start_hour: 21.5, end_hour: 9 }]) expect(checkLimitsPut({ message_quiet_hours: bad }).ok).toBe(false);
  });
  it("call hours: quarter hours between 9 am and 9 pm, from before to, a few distinct days", () => {
    expect(checkLimitsPut({ call_hours: { days: [3, 1, 2], from_minute: 600, to_minute: 1080 } })).toEqual({ ok: true, body: { call_hours: { days: [1, 2, 3], from_minute: 600, to_minute: 1080 } } });
    for (const bad of [{ days: [], from_minute: 600, to_minute: 1080 }, { days: [1, 1], from_minute: 600, to_minute: 1080 }, { days: [8], from_minute: 600, to_minute: 1080 }, { days: [1], from_minute: 530, to_minute: 1080 }, { days: [1], from_minute: 600, to_minute: 1270 }, { days: [1], from_minute: 605, to_minute: 1080 }, { days: [1], from_minute: 1080, to_minute: 600 }, { days: [1], from_minute: 600, to_minute: 600 }]) expect(checkLimitsPut({ call_hours: bad }).ok).toBe(false);
  });
  it("several changes can go together (all or nothing at the API); an unknown key, an empty body or a non-object is refused and nothing is passed on", () => {
    expect(checkLimitsPut({ messages_alone: false, message_daily_limit: 2 })).toEqual({ ok: true, body: { messages_alone: false, message_daily_limit: 2 } });
    for (const bad of [{}, null, [], "x", { sneaky: false }, { messages_alone: false, role: "owner" }]) expect(checkLimitsPut(bad).ok).toBe(false);
  });
});

describe("the choices a control may offer are always tighter than what is in force", () => {
  it("daily messages: 1 up to one below today's; a limit of 1 has nothing lower", () => {
    expect(tighter.messageDaily(3)).toEqual([1, 2]);
    expect(tighter.messageDaily(1)).toEqual([]);
    expect(tighter.messageDaily(50)).toEqual(Array.from({ length: 20 }, (_, i) => i + 1));
  });
  it("discount: 0 up to one below today's", () => {
    expect(tighter.discount(10)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
    expect(tighter.discount(0)).toEqual([]);
  });
  it("quiet hours start earlier (19 up to today's) and end later (today's up to 10)", () => {
    expect(tighter.quietStart(21)).toEqual([19, 20, 21]);
    expect(tighter.quietStart(19)).toEqual([19]);
    expect(tighter.quietEnd(9)).toEqual([9, 10]);
    expect(tighter.quietEnd(10)).toEqual([10]);
    expect(tighter.quietEnd(7)).toEqual([7, 8, 9, 10]);
  });
  it("call hours start no earlier and end no later, on quarter hours", () => {
    expect(tighter.callFrom(600, 660)).toEqual([600, 615, 630, 645]);
    expect(tighter.callTo(600, 660)).toEqual([615, 630, 645, 660]);
    expect(tighter.callFrom(540, 1140)[0]).toBe(540);
    expect(tighter.callTo(540, 1140).at(-1)).toBe(1140);
  });
});
