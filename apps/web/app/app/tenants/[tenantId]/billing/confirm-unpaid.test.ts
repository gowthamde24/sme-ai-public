import { describe, expect, it, vi } from "vitest";

const confirmOrder = vi.fn();
const confirmPlanOrder = vi.fn();
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/api/credits", async (original) => ({ ...(await original<typeof import("@/lib/api/credits")>()), confirmOrder: (...a: unknown[]) => confirmOrder(...a), confirmPlanOrder: (...a: unknown[]) => confirmPlanOrder(...a) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: "owner" }) }));

import { ApiRequestError } from "@/lib/api/client";

import { confirmPlanAction, confirmTopupAction } from "./credits-actions";

const T = "22222222-2222-4222-8222-222222222222";

describe("confirming a payment", () => {
  it("402 (the provider shows no payment yet) is its own answer, never the general failure", async () => {
    vi.stubEnv("CREDITS_SCREENS", "1");
    vi.stubEnv("BILLING_V2", "1");
    for (const [move, confirm] of [[confirmOrder, () => confirmTopupAction(T, "order_1", "pay_1", "sig_1")], [confirmPlanOrder, () => confirmPlanAction(T, "order_1", "pay_1", "sig_1")]] as const) {
      move.mockRejectedValueOnce(new ApiRequestError(402, "payment_not_verified", "x"));
      expect(await confirm()).toEqual({ ok: false, error: "not_verified" });
      move.mockRejectedValueOnce(new ApiRequestError(500, "http_error", "x"));
      expect(await confirm()).toEqual({ ok: false, error: "unavailable" });
    }
    vi.unstubAllEnvs();
  });
});
