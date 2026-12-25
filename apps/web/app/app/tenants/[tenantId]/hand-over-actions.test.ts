import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", put: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: h.role }) }));
vi.mock("@/lib/api/hand-over", async (orig) => ({ ...(await orig<typeof import("@/lib/api/hand-over")>()), putHandOver: (...a: unknown[]) => h.put(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { parseHandOver } from "@/lib/api/hand-over";

import { saveHandOverAction } from "./hand-over-actions";

const T = "22222222-2222-4222-8222-222222222222";
const V = { enabled: true, phone: "9000000011", days: [1, 2], from: 600, to: 1140 };
const NEW = { available: true, ...V };
beforeEach(() => {
  h.role = "owner";
  h.put.mockReset().mockResolvedValue(NEW);
});

describe("Save: when a caller asks for a person", () => {
  it("the Owner saves; nobody else, and nothing of another shape, reaches the API", async () => {
    expect(await saveHandOverAction(T, V)).toEqual({ ok: true, setting: NEW });
    expect(h.put).toHaveBeenCalledExactlyOnceWith("tok", T, V);
    for (const role of ["admin", "sales", "viewer"]) {
      h.role = role;
      expect(await saveHandOverAction(T, V)).toEqual({ ok: false, error: "forbidden" });
    }
    h.role = "owner";
    for (const bad of [null, {}, { ...V, enabled: "yes" }, { ...V, days: [] }, { ...V, days: [8] }, { ...V, phone: 9 }, { ...V, from: 1.5 }]) expect(await saveHandOverAction(T, bad)).toEqual({ ok: false, error: "invalid" });
    expect(await saveHandOverAction("nope", V)).toEqual({ ok: false, error: "invalid" });
    expect(h.put).toHaveBeenCalledTimes(1);
  });
  it("each refusal is a closed word; a lost answer may have saved", async () => {
    for (const [status, code, word] of [[422, "not_a_mobile", "phone"], [409, "own_line", "own_line"], [409, "number_not_possible", "not_possible"], [409, "hand_over_unavailable", "unavailable"], [403, "forbidden", "forbidden"], [422, "validation_error", "invalid"], [502, "x", "unconfirmed"]] as const) {
      h.put.mockRejectedValueOnce(new ApiRequestError(status, code, "m"));
      expect(await saveHandOverAction(T, V), code).toEqual({ ok: false, error: word });
    }
    h.put.mockRejectedValueOnce(new ApiAuthError());
    await expect(saveHandOverAction(T, V)).rejects.toThrow("redirect:/login");
  });
  it("reads the API's own shape and refuses any other", () => {
    expect(parseHandOver({ available: true, enabled: false, phone: null, days: [1], from_minute: 600, to_minute: 1440, updated_at: null })).toEqual({ available: true, enabled: false, phone: null, days: [1], from: 600, to: 1440 });
    for (const bad of [null, [], { available: true }, { available: true, enabled: false, phone: 1, days: [1], from_minute: 0, to_minute: 1 }]) expect(() => parseHandOver(bad)).toThrow();
  });
});
