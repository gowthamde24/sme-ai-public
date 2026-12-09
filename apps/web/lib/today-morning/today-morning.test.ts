import { describe, expect, it } from "vitest";

import { parseMorning } from "./types";

const FULL = {
  date: "2026-12-09",
  status: { state: "on", needs_you: 3, blockers: [{ key: "needs_phone_number", ref: "phone_numbers" }, { key: "sending_stopped", ref: null }, { key: "weird", ref: null }] },
  numbers: { calls_answered: { today: 4, yesterday: 6 }, calls_missed: { today: 0, yesterday: 1 }, new_enquiries: { today: 2, yesterday: 0 }, visits_booked: { today: 1, yesterday: 1 }, whatsapp_sent: { today: 0, yesterday: 0 }, whatsapp_waiting: 2 },
  coming_up: [{ at: "2026-12-09T10:30:00+05:30", kind: "visit", who: "Ramesh K", ref: { type: "lead", id: "x" } }, { at: "nope", kind: "visit", who: null }, { at: "2026-12-09T11:00:00+05:30", kind: "other", who: null }],
  heads_up: [{ kind: "credits_low", target_type: "billing", target_id: null }, { kind: "mystery" }],
  credits: { balance: 120 },
};

describe("Today's morning page as the API sends it", () => {
  it("reads the numbers with yesterday's, the waiting count, the blockers, the heads-up, what is coming up and the credits", () => {
    const m = parseMorning(FULL)!;
    expect(m.numbers.calls_answered).toEqual({ today: 4, yesterday: 6 });
    expect(m.whatsappWaiting).toBe(2);
    expect(m.blockers).toEqual([{ key: "needs_phone_number", ref: "phone_numbers" }, { key: "sending_stopped", ref: null }]);
    expect(m.headsUp).toEqual([{ kind: "credits_low" }]);
    expect(m.comingUp).toEqual([{ at: "2026-12-09T10:30:00+05:30", kind: "visit", who: "Ramesh K" }]);
    expect(m.credits).toBe(120);
  });
  it("what is not there stays not there: no number is invented, credits null, nothing in a part that is not a list", () => {
    const m = parseMorning({ numbers: { calls_answered: { today: 3 } }, coming_up: "x", heads_up: null, credits: null })!;
    expect(m.numbers).toEqual({});
    expect(m).toMatchObject({ blockers: [], headsUp: [], comingUp: [], credits: null, whatsappWaiting: null });
    expect(parseMorning(null)).toBeNull();
    expect(parseMorning([])).toBeNull();
  });
});
