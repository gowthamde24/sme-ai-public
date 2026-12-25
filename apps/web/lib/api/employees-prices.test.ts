import { describe, expect, it } from "vitest";

import { parseEmployee } from "./employees";

const row = (autonomy: unknown) => ({ id: "11111111-1111-4111-8111-111111111111", name: "Test", role_code: "sales", status: "on", is_default: false, autonomy });

describe("the prices switch of an employee", () => {
  it("never saved means on, the same as on a call; a saved off stays off", () => {
    for (const a of [undefined, null, {}, { may_book_visits: true }, { may_answer_prices: true }]) expect(parseEmployee(row(a)).autonomy.mayAnswerPrices).toBe(true);
    expect(parseEmployee(row({ may_answer_prices: false })).autonomy.mayAnswerPrices).toBe(false);
  });

  it("the other switches read a missing key as before", () => {
    expect(parseEmployee(row({})).autonomy).toEqual({ mayAnswerPrices: true, mayBookVisits: false, maySendMedia: false, mayTalkDues: false, maxDiscountPercent: 0, handoverOwnerAsked: true, handoverUpset: true, handoverOrderAbovePaise: null });
  });
});
