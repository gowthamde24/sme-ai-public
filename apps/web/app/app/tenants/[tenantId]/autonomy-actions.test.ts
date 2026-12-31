import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", put: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: h.role }) }));
vi.mock("@/lib/api/autonomy", async (orig) => ({ ...(await orig<typeof import("@/lib/api/autonomy")>()), putAutonomy: (...a: unknown[]) => h.put(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { saveAutonomyAction } from "./autonomy-actions";

const T = "22222222-2222-4222-8222-222222222222";
const NEW = { level: "routine_and_visits", autoReply: true, bookVisits: true, saved: true };
beforeEach(() => {
  h.role = "owner";
  h.put.mockReset().mockResolvedValue(NEW);
});

describe("Save: What it may do on its own", () => {
  it("the Owner saves one level; the new state comes back", async () => {
    expect(await saveAutonomyAction(T, "routine_and_visits")).toEqual({ ok: true, autonomy: NEW });
    expect(h.put).toHaveBeenCalledWith("tok", T, "routine_and_visits");
  });
  it("nobody else can: Admin, Sales and Viewers are refused before the API is asked", async () => {
    for (const role of ["admin", "sales", "viewer"]) {
      h.role = role;
      expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "forbidden" });
    }
    expect(h.put).not.toHaveBeenCalled();
  });
  it("only the three levels and a real workspace id; 'custom' and anything else is invalid and never sent", async () => {
    for (const bad of ["custom", "everything", "", null, 5, undefined]) expect(await saveAutonomyAction(T, bad)).toEqual({ ok: false, error: "invalid" });
    expect(await saveAutonomyAction("nope", "routine")).toEqual({ ok: false, error: "invalid" });
    expect(h.put).not.toHaveBeenCalled();
  });
  it("each refusal is a closed word: the second factor, 'not saved yet' (nothing written), forbidden, invalid", async () => {
    h.put.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "mfa" });
    h.put.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x", "second_factor")); // (what the API really sends: the reason is second_factor)
    expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "mfa" });
    h.put.mockRejectedValueOnce(new ApiRequestError(409, "not_saved", "x"));
    expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "not_saved" });
    h.put.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "forbidden" });
    h.put.mockRejectedValueOnce(new ApiRequestError(422, "validation_error", "x"));
    expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "invalid" });
  });
  it("a server error or a lost line is 'unconfirmed' (it may have been saved), never 'nothing was changed'; a rejected session goes to sign-in", async () => {
    h.put.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "unconfirmed" });
    h.put.mockRejectedValueOnce(new Error("network"));
    expect(await saveAutonomyAction(T, "routine")).toEqual({ ok: false, error: "unconfirmed" });
    h.put.mockRejectedValueOnce(new ApiAuthError("x"));
    await expect(saveAutonomyAction(T, "routine")).rejects.toThrow("redirect:/login");
  });
});
