import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ user: vi.fn(), tenant: vi.fn(), assign: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.user() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a) }));
vi.mock("@/lib/api/employees", async (orig) => ({ ...(await orig<typeof import("@/lib/api/employees")>()), assignEmployee: (...a: unknown[]) => h.assign(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { assignEmployeeAction } from "./assign-actions";

const T = "66666666-6666-4666-8666-666666666666";
const ID = "77777777-7777-4777-8777-777777777777";
const E = "88888888-8888-4888-8888-888888888888";
beforeEach(() => {
  vi.stubEnv("EMPLOYEES", "1");
  h.user.mockReset().mockResolvedValue({ accessToken: "tok" });
  h.tenant.mockReset().mockResolvedValue({ role: "owner" });
  h.assign.mockReset().mockResolvedValue({ kind: "task", id: ID, employeeId: E });
});

describe("Who does it: the move", () => {
  it("Owner and Admin send ONE choice (an employee, or null for the main assistant) for a task or a job", async () => {
    expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: true, employeeId: E });
    expect(h.assign).toHaveBeenCalledWith("tok", T, { kind: "task", id: ID, employeeId: E });
    h.tenant.mockResolvedValue({ role: "admin" });
    h.assign.mockResolvedValue({ kind: "job", id: ID, employeeId: null });
    expect(await assignEmployeeAction(T, "job", ID, null)).toEqual({ ok: true, employeeId: null });
    expect(h.assign).toHaveBeenLastCalledWith("tok", T, { kind: "job", id: ID, employeeId: null });
  });
  it("Sales and Viewers are refused before the API is asked", async () => {
    for (const role of ["sales", "viewer"]) {
      h.tenant.mockResolvedValue({ role });
      expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: false, error: "forbidden" });
    }
    expect(h.assign).not.toHaveBeenCalled();
  });
  it("anything that is not a task or job, or not an id, is refused without a request; the flag off is not available", async () => {
    for (const bad of [["x", ID, E], ["task", "nope", E], ["task", ID, "nope"], ["task", ID, 5], [undefined, ID, E]] as const) {
      expect(await assignEmployeeAction(T, ...(bad as [unknown, unknown, unknown]))).toEqual({ ok: false, error: "validation_error" });
    }
    expect(await assignEmployeeAction("nope", "task", ID, E)).toEqual({ ok: false, error: "not_found" });
    expect(h.assign).not.toHaveBeenCalled();
    vi.stubEnv("EMPLOYEES", "");
    expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: false, error: "not_found" });
  });
  it("a finished task or an employee that is gone is not_found; a server error or a lost line is unconfirmed (never 'nothing changed')", async () => {
    h.assign.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: false, error: "not_found" });
    h.assign.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: false, error: "unconfirmed" });
    h.assign.mockRejectedValueOnce(new Error("network"));
    expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: false, error: "unconfirmed" });
  });
  it("a signed-out person goes to sign-in", async () => {
    h.tenant.mockRejectedValueOnce(new ApiAuthError("x"));
    await expect(assignEmployeeAction(T, "task", ID, E)).rejects.toThrow("redirect:/login");
  });
  it("the missing second factor (code mfa_required, reason second_factor) says so: nothing was saved, so it is NOT 'unconfirmed'", async () => {
    h.assign.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x", "second_factor"));
    expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: false, error: "mfa_required" });
    h.assign.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    expect(await assignEmployeeAction(T, "task", ID, E)).toEqual({ ok: false, error: "unconfirmed" });
  });
});
