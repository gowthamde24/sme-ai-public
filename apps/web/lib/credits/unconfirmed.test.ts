import { describe, expect, it } from "vitest";

import { unconfirmed } from "./unconfirmed";

describe("a payment the server has not confirmed", () => {
  it("only 'the server sees no payment' after a window that did not say paid lets the owner pay again", () => {
    expect(unconfirmed("not_verified", false)).toEqual({ line: "cr.pay.nopay", hold: false });
    expect(unconfirmed("not_verified", true)).toEqual({ line: "cr.pay.notyet", hold: true });
    for (const paid of [true, false]) {
      expect(unconfirmed("mfa", paid)).toEqual({ line: "cr.pay.mfa", hold: true });
      for (const error of ["unchecked", "unavailable", "forbidden", "amount", "billing_state"] as const) expect(unconfirmed(error, paid)).toEqual({ line: "cr.pay.unknown", hold: true });
    }
  });
});
