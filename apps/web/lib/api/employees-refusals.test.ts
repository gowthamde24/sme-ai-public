import { describe, expect, it } from "vitest";

import { ApiRequestError } from "./client";
import { refusalOf } from "./employees";

describe("an employee's words that ask for a code, an ID, bank details or threaten (C1, 2 Dec 2026)", () => {
  it("422 instructions_not_allowed is its own plain refusal, not 'check what you wrote'", () => {
    expect(refusalOf(new ApiRequestError(422, "instructions_not_allowed", "x"))).toEqual({ ok: false, error: "instructions_not_allowed" });
    expect(refusalOf(new ApiRequestError(422, "validation_error", "x"))).toEqual({ ok: false, error: "validation_error" });
  });
});
