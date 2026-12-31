import { describe, expect, it, vi } from "vitest";

import * as client from "./client";
import { ApiRequestError } from "./client";
import { refusalOf } from "./employees";

describe("an employee's words that ask for a code, an ID, bank details or threaten (C1, 2 Dec 2026)", () => {
  it("422 instructions_not_allowed is its own plain refusal, not 'check what you wrote'", () => {
    expect(refusalOf(new ApiRequestError(422, "instructions_not_allowed", "x"))).toEqual({ ok: false, error: "instructions_not_allowed" });
    expect(refusalOf(new ApiRequestError(422, "validation_error", "x"))).toEqual({ ok: false, error: "validation_error" });
  });
  it("the missing second factor (code mfa_required, reason second_factor) is its own refusal, never 'forbidden'", () => {
    expect(refusalOf(new ApiRequestError(403, "mfa_required", "x", "second_factor"))).toEqual({ ok: false, error: "mfa_required" });
    expect(refusalOf(new ApiRequestError(403, "mfa_required", "x"))).toEqual({ ok: false, error: "mfa_required" });
    expect(refusalOf(new ApiRequestError(403, "forbidden", "x"))).toEqual({ ok: false, error: "forbidden" });
  });
});

describe("assignEmployee (POST /assign)", () => {
  it("sends the kind, the id and the employee (or null) and reads the answer back", async () => {
    const T = "66666666-6666-4666-8666-666666666666";
    const ID = "77777777-7777-4777-8777-777777777777";
    const E = "88888888-8888-4888-8888-888888888888";
    const api = vi.spyOn(client, "apiRequest").mockResolvedValueOnce({ kind: "task", id: ID, employee_id: E }).mockResolvedValueOnce({ kind: "job", id: ID, employee_id: null });
    const { assignEmployee } = await import("./employees");
    expect(await assignEmployee("tok", T, { kind: "task", id: ID, employeeId: E })).toEqual({ kind: "task", id: ID, employeeId: E });
    expect(api).toHaveBeenCalledWith(`/v1/tenants/${T}/employees/assign`, "tok", { method: "POST", body: JSON.stringify({ kind: "task", id: ID, employee_id: E }) });
    expect(await assignEmployee("tok", T, { kind: "job", id: ID, employeeId: null })).toEqual({ kind: "job", id: ID, employeeId: null });
    expect(JSON.parse((api.mock.calls[1][2] as { body: string }).body)).toEqual({ kind: "job", id: ID, employee_id: null });
    await expect(assignEmployee("tok", T, { kind: "task", id: "nope", employeeId: null })).rejects.toThrow();
    api.mockRestore();
  });
  it("an unknown word: the API said no (4xx) = refused; it could not answer (5xx) = unavailable", () => {
    expect(refusalOf(new ApiRequestError(409, "a_new_word", "x"))).toEqual({ ok: false, error: "refused" });
    expect(refusalOf(new ApiRequestError(503, "a_new_word", "x"))).toEqual({ ok: false, error: "unavailable" });
  });
});
