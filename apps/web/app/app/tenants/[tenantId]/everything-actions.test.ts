import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ user: vi.fn(), tenant: vi.fn(), older: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.user() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a) }));
vi.mock("@/lib/everything/source", async (orig) => ({ ...(await orig<typeof import("@/lib/everything/source")>()), readOlder: (...a: unknown[]) => h.older(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));

import { ApiAuthError } from "@/lib/api/client";

import { olderEverythingAction } from "./everything-actions";

const T = "66666666-6666-4666-8666-666666666666";
beforeEach(() => {
  vi.stubEnv("APP_V4", "1");
  h.user.mockReset().mockResolvedValue({ accessToken: "tok" });
  h.tenant.mockReset().mockResolvedValue({ role: "owner" });
  h.older.mockReset().mockResolvedValue({ entries: [], cursors: {}, missing: [] });
});

describe("Everything it did: Show older (a read)", () => {
  it("Owner and Admin read the next page with the cursors they sent, once", async () => {
    expect((await olderEverythingAction(T, { calls: "c1", messages: "m1" })).ok).toBe(true);
    expect(h.older).toHaveBeenCalledWith({ token: "tok", tenantId: T }, { calls: "c1", messages: "m1" });
    h.tenant.mockResolvedValue({ role: "admin" });
    expect((await olderEverythingAction(T, { calls: "c1" })).ok).toBe(true);
  });
  it("Sales and Viewers cannot; the API is not asked", async () => {
    for (const role of ["sales", "viewer"]) {
      h.tenant.mockResolvedValue({ role });
      expect(await olderEverythingAction(T, { calls: "c1" })).toEqual({ ok: false, error: "forbidden" });
    }
    expect(h.older).not.toHaveBeenCalled();
  });
  it("only known kinds with short plain cursors are passed on; nothing to ask is an empty answer, not a request", async () => {
    await olderEverythingAction(T, { calls: "c1", sneaky: "x", messages: "bad cursor", changes: 5 });
    expect(h.older).toHaveBeenCalledWith(expect.anything(), { calls: "c1" });
    h.older.mockClear();
    expect(await olderEverythingAction(T, { calls: "no good" })).toEqual({ ok: true, entries: [], cursors: {}, missing: [] });
    expect(await olderEverythingAction(T, "x")).toEqual({ ok: true, entries: [], cursors: {}, missing: [] });
    expect(h.older).not.toHaveBeenCalled();
  });
  it("the screens off or a bad id: not available; a failure is `down`; a signed-out person goes to sign-in", async () => {
    expect(await olderEverythingAction("nope", { calls: "c1" })).toEqual({ ok: false, error: "not_available" });
    vi.stubEnv("APP_V4", "");
    expect(await olderEverythingAction(T, { calls: "c1" })).toEqual({ ok: false, error: "not_available" });
    vi.stubEnv("APP_V4", "1");
    h.older.mockRejectedValueOnce(new Error("boom"));
    expect(await olderEverythingAction(T, { calls: "c1" })).toEqual({ ok: false, error: "down" });
    h.tenant.mockRejectedValueOnce(new ApiAuthError("x"));
    await expect(olderEverythingAction(T, { calls: "c1" })).rejects.toThrow("redirect:/login");
  });
});
