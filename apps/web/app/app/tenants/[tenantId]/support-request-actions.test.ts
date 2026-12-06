import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({
  tenant: vi.fn(),
  revalidate: vi.fn(),
  create: vi.fn(),
  redirect: vi.fn((to: string) => {
    throw new Error(`redirect:${to}`);
  }),
}));
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => h.revalidate(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => h.redirect(to) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok-1" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a) }));
vi.mock("@/lib/api/support-requests", async (orig) => ({ ...(await orig<typeof import("@/lib/api/support-requests")>()), createSupportRequest: (...a: unknown[]) => h.create(...a) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { sendSetupRequestAction } from "./support-request-actions";

const T = "22222222-2222-4222-8222-222222222222";
beforeEach(() => {
  vi.clearAllMocks();
  h.tenant.mockResolvedValue({ role: "owner" });
  h.create.mockResolvedValue({ request: { id: "r" }, exists: false });
});

describe("Have us set it up: the Owner or an Admin asks our team, one request", () => {
  it("sends the API's word for the tool (the page's id is mapped) with the person's own token, and the note only when there is one", async () => {
    expect(await sendSetupRequestAction(T, "sheet")).toEqual({ ok: true, exists: false });
    expect(h.create).toHaveBeenCalledWith("tok-1", T, { tool: "sheets" });
    await sendSetupRequestAction(T, "out-hubspot", "  call after 5 pm \n please ");
    expect(h.create).toHaveBeenLastCalledWith("tok-1", T, { tool: "hubspot", note: "call after 5 pm please" }); // control characters become spaces, the ends are trimmed
    expect(h.revalidate).toHaveBeenCalledWith(`/app/tenants/${T}/connectors`);
  });
  it("says when that tool already had an open request", async () => {
    h.create.mockResolvedValueOnce({ request: { id: "r" }, exists: true });
    expect(await sendSetupRequestAction(T, "hubspot")).toEqual({ ok: true, exists: true });
  });
  it("an Admin may; Sales and Viewer are refused before the API is asked", async () => {
    h.tenant.mockResolvedValue({ role: "admin" });
    expect(await sendSetupRequestAction(T, "hubspot")).toMatchObject({ ok: true });
    h.create.mockClear();
    for (const role of ["sales", "viewer"]) {
      h.tenant.mockResolvedValue({ role });
      expect(await sendSetupRequestAction(T, "hubspot")).toEqual({ ok: false, error: "forbidden" });
    }
    expect(h.create).not.toHaveBeenCalled();
  });
  it("a tool that is not on the list, a workspace that is not one, a note that is not text or is over 300 letters: invalid, nothing sent", async () => {
    expect(await sendSetupRequestAction(T, "nope")).toEqual({ ok: false, error: "invalid" });
    expect(await sendSetupRequestAction(T, 7)).toEqual({ ok: false, error: "invalid" });
    expect(await sendSetupRequestAction("not-a-uuid", "hubspot")).toEqual({ ok: false, error: "invalid" });
    expect(await sendSetupRequestAction(T, "hubspot", 5)).toEqual({ ok: false, error: "invalid" });
    expect(await sendSetupRequestAction(T, "hubspot", "x".repeat(301))).toEqual({ ok: false, error: "invalid" });
    expect(h.create).not.toHaveBeenCalled();
    expect(await sendSetupRequestAction(T, "hubspot", "x".repeat(300))).toMatchObject({ ok: true });
  });
  it("a refusal of the API is ONE closed word: switched off (404), too many (429), a note with an ID or health word (422 sensitive), any other 422, no right (403), anything else", async () => {
    const cases: [ApiRequestError | Error, string][] = [
      [new ApiRequestError(404, "not_found", "x"), "unavailable"],
      [new ApiRequestError(429, "rate_limited", "x"), "rate_limited"],
      [new ApiRequestError(422, "sensitive_field_refused", "x"), "sensitive"],
      [new ApiRequestError(422, "validation_error", "x"), "invalid"],
      [new ApiRequestError(403, "forbidden", "x"), "forbidden"],
      [new ApiRequestError(500, "boom", "x"), "down"],
      [new Error("network"), "down"],
    ];
    for (const [error, word] of cases) {
      h.create.mockRejectedValueOnce(error);
      expect(await sendSetupRequestAction(T, "hubspot"), word).toEqual({ ok: false, error: word });
    }
    expect(h.revalidate).not.toHaveBeenCalled();
  });
  it("a refused session is the sign-in page", async () => {
    h.create.mockRejectedValueOnce(new ApiAuthError());
    await expect(sendSetupRequestAction(T, "hubspot")).rejects.toThrow("redirect:/login");
  });
});
