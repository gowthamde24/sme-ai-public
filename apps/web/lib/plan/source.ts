import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { CASHFREE_REF, CHECKOUT_REF, RAZORPAY_REF, getBilling, getPlans, postCancel, postCheckout, postResume, postTrial, toWorkspacePlan as fromApi } from "./api";
import { CATALOGUE, catalogueFrom } from "./catalogue";
import { cashfreeCheckout, planScreens, razorpayCheckout } from "./flag";
import { MOCK_COOKIE, cancel, encodeMock, endTrial, fixPayment, parseMock, startTrial, toWorkspacePlan, type MockState } from "./mock";
import type { CheckoutResult, PlanCatalogue, PlanCtx, PlanResult, WorkspacePlan } from "./types";

/**
 * Where the plan screens get the plans and a workspace's place in them from, and where their moves go (job DK). `mock` is the in-cookie fake provider (lib/plan/mock.ts); `on` is the API of job DI (lib/plan/api.ts):
 * GET /v1/plans, GET /v1/tenants/{id}/billing, POST …/billing/trial, POST …/billing/cancel. `off` reads nothing. The API has no move to put a failed payment right and none to jump the trial forward, so those two
 * are `not_available` outside the fake cookie. SERVER ONLY.
 */
const REFUSALS: Record<string, Extract<PlanResult, { ok: false }>["error"]> = { plan_unknown: "invalid", trial_already_started: "already", payment_method_declined: "declined", forbidden: "forbidden", workspace_read_only: "read_only", api_unreachable: "not_available" };

/** A call to the API that gives an answer, or null (the card says "Not available yet"); a session the API refused goes to the sign-in page. */
async function read<T>(call: () => Promise<T>): Promise<T | null> {
  try {
    return await call();
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return null;
  }
}
async function move(call: () => Promise<unknown>): Promise<PlanResult> {
  try {
    await call();
    return { ok: true };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: error instanceof ApiRequestError ? (REFUSALS[error.code] ?? "invalid") : "not_available" };
  }
}

const mockState = async (): Promise<MockState> => parseMock((await cookies()).get(MOCK_COOKIE)?.value);
async function save(m: MockState): Promise<void> {
  (await cookies()).set(MOCK_COOKIE, encodeMock(m), { httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", maxAge: 60 * 60 * 24, path: "/" });
}
async function mocked(step: (m: MockState) => { next: MockState } | { error: Extract<PlanResult, { ok: false }>["error"] }): Promise<PlanResult> {
  const out = step(await mockState());
  if ("error" in out) return { ok: false, error: out.error };
  await save(out.next);
  return { ok: true };
}

export async function readCatalogue(ctx: PlanCtx): Promise<PlanCatalogue | null> {
  const mode = planScreens();
  if (mode === "mock") return CATALOGUE;
  if (mode !== "on") return null;
  const out = await read(() => getPlans(ctx));
  return out ? catalogueFrom(out) : null;
}

export async function readWorkspacePlan(ctx: PlanCtx, now: Date = new Date()): Promise<WorkspacePlan | null> {
  const mode = planScreens();
  if (mode === "mock") return toWorkspacePlan(await mockState(), now);
  if (mode !== "on") return null;
  const out = await read(() => getBilling(ctx));
  return out ? fromApi(out) : null;
}

/** A test choice by its name, or what Razorpay's Checkout returned (checked to the letter: a made-up ref never reaches the API). */
const refOf = (method: string): string | null => (razorpayCheckout() && RAZORPAY_REF.test(method) ? method : cashfreeCheckout() !== "off" && CASHFREE_REF.test(method) ? method : (CHECKOUT_REF[method] ?? null));

/**
 * Step 1 of paying with the real checkout (RAZORPAY_CHECKOUT=1, PLAN_SCREENS=1): ask the API for a session. Razorpay's answer carries only PUBLIC values. Anything that means "the API has no such route yet" (404, 405) is the fake provider, so the test choices stay. The API's own words are never shown.
 */
export async function startCheckout(ctx: PlanCtx, planId: string): Promise<CheckoutResult> {
  if (planScreens() !== "on" || (!razorpayCheckout() && cashfreeCheckout() === "off")) return { ok: true, provider: "fake" };
  try {
    const c = await postCheckout(ctx, String(planId));
    if (c.provider === "cashfree" && c.orderId && c.paymentSessionId && cashfreeCheckout() !== "off") return { ok: true, provider: "cashfree", orderId: c.orderId, paymentSessionId: c.paymentSessionId, mode: c.mode ?? "test", amountPaise: c.amountPaise };
    if (c.provider === "fake" || c.provider === "cashfree" || c.keyId === null || c.subscriptionId === null) return { ok: true, provider: "fake" };
    return { ok: true, provider: "razorpay", keyId: c.keyId, subscriptionId: c.subscriptionId, amountPaise: c.amountPaise };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.status === 404 || error.status === 405) return { ok: true, provider: "fake" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 409) return { ok: false, error: error.code === "plan_has_no_price" ? "no_price" : "already" };
      if (error.status === 422) return { ok: false, error: "invalid" };
      if (error.status === 503) return { ok: false, error: "unavailable" };
    }
    return { ok: false, error: "unavailable" };
  }
}

export async function startPlanTrial(ctx: PlanCtx, planId: string, method: string): Promise<PlanResult> {
  const mode = planScreens();
  if (mode === "mock") return mocked((m) => startTrial(m, planId, method));
  if (mode !== "on") return { ok: false, error: "not_available" };
  const ref = refOf(method);
  if (!ref) return { ok: false, error: "no_payment_method" }; // the trial starts WITH a payment method
  return move(() => postTrial(ctx, planId, ref));
}
/** Paying again after a lapse: only the API has it (the fake provider never lapses a plan into "pay again"). */
export async function resumePlan(ctx: PlanCtx, planId: string, method: string): Promise<PlanResult> {
  if (planScreens() !== "on") return { ok: false, error: "not_available" };
  const ref = refOf(method);
  if (!ref) return { ok: false, error: "no_payment_method" };
  return move(() => postResume(ctx, planId, ref));
}
export async function cancelPlan(ctx: PlanCtx): Promise<PlanResult> {
  const mode = planScreens();
  if (mode === "mock") return mocked(cancel);
  if (mode !== "on") return { ok: false, error: "not_available" };
  return move(() => postCancel(ctx));
}
export async function fixPlanPayment(): Promise<PlanResult> {
  return planScreens() === "mock" ? mocked(fixPayment) : { ok: false, error: "not_available" };
}
export async function endPlanTrial(): Promise<PlanResult> {
  return planScreens() === "mock" ? mocked(endTrial) : { ok: false, error: "not_available" };
}
