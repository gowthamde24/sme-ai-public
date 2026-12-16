import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiContractError, ApiRequestError } from "@/lib/api/client";

const requireUser = vi.fn();
vi.mock("next/navigation", () => ({ redirect: vi.fn(), notFound: vi.fn() }));
vi.mock("next/headers", () => ({ headers: async () => ({ get: () => "/staff" }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { signOut: vi.fn() } }) }));
const apiAccessRequest = vi.fn();
vi.mock("@/lib/staff/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/staff/api")>()), apiAccessRequest: (...a: unknown[]) => apiAccessRequest(...a) }));

import { askOwnerAction } from "./actions";

const ID = "00000000-0000-4000-8000-000000000003";
const keep = { ...process.env };

beforeEach(() => {
  vi.clearAllMocks();
  requireUser.mockResolvedValue({ id: "u1", email: "staff@example.test", accessToken: "tok" });
  process.env.STAFF_CONSOLE = "1";
});
afterEach(() => {
  process.env = { ...keep };
});

describe("askOwnerAction (POST /v1/admin/businesses/{id}/access-request)", () => {
  it("sends the trimmed words with the person's own token and returns the request", async () => {
    const open = { requested: true, id: "r1", state: "open", createdAt: "2026-12-16T09:15:00Z", expiresAt: "2026-12-17T09:15:00Z" };
    apiAccessRequest.mockResolvedValueOnce(open);
    expect(await askOwnerAction(ID, "  calls are not answered  ")).toEqual({ ok: true, data: open });
    expect(apiAccessRequest).toHaveBeenCalledWith("tok", ID, "calls are not answered");
  });
  it("checks the inputs before asking", async () => {
    expect(await askOwnerAction("not-a-uuid", "a good reason")).toEqual({ ok: false, failure: "invalid" });
    expect(await askOwnerAction(ID, " ab ")).toEqual({ ok: false, failure: "reason_required" });
    expect(await askOwnerAction(ID, "x".repeat(301))).toEqual({ ok: false, failure: "reason_required" });
    expect(apiAccessRequest).not.toHaveBeenCalled();
  });
  it("each refusal comes back as a closed word", async () => {
    const cases: [unknown, string][] = [
      [new ApiRequestError(422, "reason_required", "x"), "reason_required"],
      [new ApiRequestError(403, "not_staff", "x"), "no_access"],
      [new ApiRequestError(403, "second_factor_required", "x"), "no_access"],
      [new ApiRequestError(404, "not_found", "x"), "not_found"],
      [new ApiRequestError(401, "session_ended", "x"), "signed_out"],
      [new ApiAuthError("x"), "signed_out"],
      [new ApiContractError("Unexpected access request in a staff console response."), "unavailable"],
    ];
    const err = vi.spyOn(console, "error").mockImplementation(() => undefined);
    for (const [error, failure] of cases) {
      apiAccessRequest.mockRejectedValueOnce(error);
      const out = await askOwnerAction(ID, "a good reason");
      expect(out.ok ? null : out.failure).toBe(failure);
    }
    err.mockRestore();
  });
  it("the sample answers like the API (STAFF_CONSOLE=mock)", async () => {
    process.env.STAFF_CONSOLE = "mock";
    const out = await askOwnerAction(ID, "a good reason");
    expect(out.ok && out.data.requested).toBe(true);
    expect(apiAccessRequest).not.toHaveBeenCalled();
  });
});
