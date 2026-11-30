import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ tenant: vi.fn(), request: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (real) => ({ ...(await real<typeof import("@/lib/api/client")>()), fetchTenant: h.tenant, apiRequest: h.request }));

import { ApiRequestError } from "@/lib/api/client";

import { startPlanAction } from "./credits-actions";

const T = "11111111-1111-4111-8111-111111111111";

describe("starting a first plan (C1's references)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.tenant.mockResolvedValue({ role: "owner" });
    h.request.mockResolvedValue({});
  });
  it("sends cf:<order> for Cashfree and exactly pm_fake_ok for the API's test provider", async () => {
    await startPlanAction(T, "payg", "order_9", "cashfree");
    await startPlanAction(T, "payg", "fake", "fake");
    expect(h.request.mock.calls.map((c) => JSON.parse(c[2].body).checkout_ref)).toEqual(["cf:order_9", "pm_fake_ok"]);
  });
  it("402 means not paid (nothing started); anyone but the Owner is refused before the API is asked", async () => {
    h.request.mockRejectedValueOnce(new ApiRequestError(402, "payment_not_verified", "no"));
    expect(await startPlanAction(T, "payg", "order_9", "cashfree")).toEqual({ ok: false, error: "not_verified" });
    h.request.mockClear();
    h.tenant.mockResolvedValue({ role: "admin" });
    expect(await startPlanAction(T, "payg", "order_9", "cashfree")).toEqual({ ok: false, error: "forbidden" });
    expect(h.request).not.toHaveBeenCalled();
  });
});
