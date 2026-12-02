import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ user: vi.fn(), tenant: vi.fn(), put: vi.fn(), revalidate: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.user() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a) }));
vi.mock("@/lib/api/limits", () => ({ putLimits: (...a: unknown[]) => h.put(...a) }));
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => h.revalidate(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { putLimitsAction } from "./limits-actions";

const T = "66666666-6666-4666-8666-666666666666";
beforeEach(() => {
  vi.stubEnv("APP_V4", "1");
  h.user.mockReset().mockResolvedValue({ accessToken: "tok" });
  h.tenant.mockReset().mockResolvedValue({ role: "owner" });
  h.put.mockReset().mockResolvedValue({});
  h.revalidate.mockReset();
});

describe("Settings > Limits: make a limit tighter (the Owner only)", () => {
  it("the Owner's checked change goes to the API once, with their own token, and the settings page is read again", async () => {
    expect(await putLimitsAction(T, { messages_alone: false })).toEqual({ ok: true });
    expect(h.put).toHaveBeenCalledWith("tok", T, { messages_alone: false });
    expect(h.revalidate).toHaveBeenCalledWith(`/app/tenants/${T}/settings`);
  });
  it("an Admin, Sales and a Viewer cannot: the API is not asked", async () => {
    for (const role of ["admin", "sales", "viewer"]) {
      h.tenant.mockResolvedValue({ role });
      expect(await putLimitsAction(T, { messages_alone: false })).toEqual({ ok: false, error: "forbidden" });
    }
    expect(h.put).not.toHaveBeenCalled();
  });
  it("a body that is not tighter in SHAPE (a switch on, an unknown key, nothing), a bad id and the screens off are refused first", async () => {
    for (const bad of [{ messages_alone: true }, { role: "owner" }, {}, null, { message_daily_limit: 99 }]) expect(await putLimitsAction(T, bad)).toEqual({ ok: false, error: "invalid" });
    expect(await putLimitsAction("nope", { messages_alone: false })).toEqual({ ok: false, error: "invalid" });
    vi.stubEnv("APP_V4", "");
    expect(await putLimitsAction(T, { messages_alone: false })).toEqual({ ok: false, error: "not_available" });
    expect(h.put).not.toHaveBeenCalled();
  });
  it("each answer of the API is one closed word", async () => {
    const cases: [ApiRequestError, string][] = [
      [new ApiRequestError(422, "would_loosen", "x"), "would_loosen"],
      [new ApiRequestError(422, "invalid", "x"), "invalid"],
      [new ApiRequestError(422, "unknown_field", "x"), "invalid"],
      [new ApiRequestError(409, "not_saved", "x"), "not_saved"],
      [new ApiRequestError(409, "limits_elsewhere", "x"), "limits_elsewhere"],
      [new ApiRequestError(403, "forbidden", "x"), "forbidden"],
      [new ApiRequestError(403, "workspace_read_only", "x"), "read_only"],
      [new ApiRequestError(404, "not_found", "x"), "not_available"],
    ];
    for (const [err, word] of cases) {
      h.put.mockRejectedValueOnce(err);
      expect((await putLimitsAction(T, { messages_alone: false }))).toMatchObject({ ok: false, error: word });
    }
  });
  it("a server error or a lost connection is `unconfirmed` (it may have been applied); nothing is shown as saved", async () => {
    for (const e of [new ApiRequestError(500, "boom", "x"), new ApiRequestError(503, "x", "x"), new Error("network")]) {
      h.put.mockRejectedValueOnce(e);
      expect(await putLimitsAction(T, { messages_alone: false })).toEqual({ ok: false, error: "unconfirmed" });
    }
    expect(h.revalidate).not.toHaveBeenCalled();
  });
  it("a signed-out person goes to the sign-in page", async () => {
    h.tenant.mockRejectedValueOnce(new ApiAuthError("x"));
    await expect(putLimitsAction(T, { messages_alone: false })).rejects.toThrow("redirect:/login");
  });
});
