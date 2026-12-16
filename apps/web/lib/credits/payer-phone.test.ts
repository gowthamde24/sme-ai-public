import { describe, expect, it } from "vitest";

import { payerPhone } from "./payer-phone";

describe("payerPhone: the optional mobile for the payment page, by the API's own rule", () => {
  it("empty is fine (nothing is sent)", () => {
    for (const v of [undefined, null, "", "   ", " - "]) expect(payerPhone(v), String(v)).toBe("");
  });
  it("a 10-digit Indian mobile, with or without +91, 91 or 0, spaces and dashes, becomes the 10 digits", () => {
    for (const v of ["9848022338", "+91 98480 22338", "91-98480-22338", "098480 22338", "6000000000"]) expect(payerPhone(v), v).toMatch(/^[6-9]\d{9}$/);
    expect(payerPhone("+91 98480-22338")).toBe("9848022338");
  });
  it("anything else is refused: a landline-like start, too short or long, letters, another country, not text", () => {
    for (const v of ["5848022338", "984802233", "98480223381", "98480abc38", "+1 415 555 0100", "+44 7700 900000", 9848022338, "9".repeat(30)]) expect(payerPhone(v), String(v)).toBeNull();
  });
});
