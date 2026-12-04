import { describe, expect, it, vi } from "vitest";

const confirmOrder = vi.fn();
const confirmPlanOrder = vi.fn();
const startPlan = vi.fn();
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/api/credits", async (original) => ({ ...(await original<typeof import("@/lib/api/credits")>()), confirmOrder: (...a: unknown[]) => confirmOrder(...a), confirmPlanOrder: (...a: unknown[]) => confirmPlanOrder(...a), startPlan: (...a: unknown[]) => startPlan(...a) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: "owner" }) }));

import { ApiRequestError } from "@/lib/api/client";

import { confirmPlanAction, confirmTopupAction, startPlanAction } from "./credits-actions";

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

describe("the provider could not be asked (503 payment_check_unavailable)", () => {
  it("is `unchecked` on all three confirms, never `not_verified`; another 503 stays the general failure", async () => {
    vi.stubEnv("CREDITS_SCREENS", "1");
    vi.stubEnv("BILLING_V2", "1");
    const moves = [
      [confirmOrder, () => confirmTopupAction(T, "order_1", "pay_1", "sig_1")],
      [confirmPlanOrder, () => confirmPlanAction(T, "order_1", "pay_1", "sig_1")],
      [startPlan, () => startPlanAction(T, "growth", "order_1", "cashfree")],
    ] as const;
    for (const [move, confirm] of moves) {
      move.mockRejectedValueOnce(new ApiRequestError(503, "payment_check_unavailable", "x"));
      expect(await confirm()).toEqual({ ok: false, error: "unchecked" });
      move.mockRejectedValueOnce(new ApiRequestError(503, "service_unavailable", "x"));
      expect(await confirm()).toEqual({ ok: false, error: "unavailable" });
      move.mockRejectedValueOnce(new ApiRequestError(402, "payment_not_verified", "x"));
      expect(await confirm()).toEqual({ ok: false, error: "not_verified" });
    }
    vi.unstubAllEnvs();
  });
});
