import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", put: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: h.role }) }));
vi.mock("@/lib/api/text-retention", async (orig) => ({ ...(await orig<typeof import("@/lib/api/text-retention")>()), putTextRetention: (...a: unknown[]) => h.put(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { saveTextRetentionAction } from "./retention-actions";

const T = "22222222-2222-4222-8222-222222222222";
const NEW = { days: 90, options: [30, 90, 180, 365] };
beforeEach(() => {
  h.role = "owner";
  h.put.mockReset().mockResolvedValue(NEW);
});

describe("Save: how long call text is kept", () => {
  it("the Owner saves days, or null for never; the new state comes back", async () => {
    expect(await saveTextRetentionAction(T, 90)).toEqual({ ok: true, retention: NEW });
    expect(h.put).toHaveBeenCalledWith("tok", T, 90);
    await saveTextRetentionAction(T, null);
    expect(h.put).toHaveBeenLastCalledWith("tok", T, null);
  });
  it("nobody else can: Admin, Sales and Viewers are refused before the API is asked", async () => {
    for (const role of ["admin", "sales", "viewer"]) {
      h.role = role;
      expect(await saveTextRetentionAction(T, 30)).toEqual({ ok: false, error: "forbidden" });
    }
    expect(h.put).not.toHaveBeenCalled();
  });
  it("only 30, 90, 180, 365 or null and a real workspace id; anything else is invalid and never sent", async () => {
    for (const bad of [7, 0, "30", undefined, -1, 366]) expect(await saveTextRetentionAction(T, bad)).toEqual({ ok: false, error: "invalid" });
    expect(await saveTextRetentionAction("nope", 30)).toEqual({ ok: false, error: "invalid" });
    expect(h.put).not.toHaveBeenCalled();
  });
  it("each refusal is a closed word; a server error or a lost line may or may not have saved", async () => {
    h.put.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await saveTextRetentionAction(T, 30)).toEqual({ ok: false, error: "mfa" });
    h.put.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x", "second_factor")); // (what the API really sends)
    expect(await saveTextRetentionAction(T, 30)).toEqual({ ok: false, error: "mfa" });
    h.put.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect(await saveTextRetentionAction(T, 30)).toEqual({ ok: false, error: "forbidden" });
    h.put.mockRejectedValueOnce(new ApiRequestError(422, "validation_error", "x"));
    expect(await saveTextRetentionAction(T, 30)).toEqual({ ok: false, error: "invalid" });
    h.put.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    expect(await saveTextRetentionAction(T, 30)).toEqual({ ok: false, error: "unconfirmed" });
    h.put.mockRejectedValueOnce(new Error("network"));
    expect(await saveTextRetentionAction(T, 30)).toEqual({ ok: false, error: "unconfirmed" });
  });
  it("a lost session goes to sign-in", async () => {
    h.put.mockRejectedValueOnce(new ApiAuthError());
    await expect(saveTextRetentionAction(T, 30)).rejects.toThrow("redirect:/login");
  });
});
