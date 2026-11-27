import type { BillingOut, MeterOut, PlanOut, PlansOut } from "@contracts/billing";

import { ApiContractError, apiRequest } from "@/lib/api/client";

import type { PlanCtx, WorkspacePlan } from "./types";

/**
 * The plans and billing endpoints of OUR API (job DI, docs/contracts/plans-billing.md), for the signed-in person's own token. SERVER ONLY. Answers are checked, not trusted: a body that is not the contracted shape is an
 * ApiContractError (the card then says "Not available yet"), never drawn. Nothing here knows a card number: the trial starts with a `checkout_ref` the payment provider's checkout produced (only the fake provider exists).
 */
const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const isStr = (v: unknown): v is string => typeof v === "string";
const numOrNull = (v: unknown): boolean => v === null || isNum(v);
const strOrNull = (v: unknown): boolean => v === undefined || v === null || isStr(v);

function validPlan(p: unknown): p is PlanOut {
  return (
    isRecord(p) &&
    isStr(p.id) &&
    (p.kind === "trial" || p.kind === "main" || p.kind === "calls") &&
    isNum(p.sort) &&
    isRecord(p.name) &&
    isStr(p.name.en) &&
    numOrNull(p.price_paise_monthly) &&
    isRecord(p.allowances) &&
    numOrNull(p.allowances.call_minutes) &&
    numOrNull(p.allowances.whatsapp_messages) &&
    isRecord(p.limits) &&
    isNum(p.limits.users) &&
    isNum(p.limits.workspaces)
  );
}
export function parsePlans(json: unknown): PlansOut {
  if (!isRecord(json) || !isRecord(json.trial) || !isNum(json.trial.days) || !isNum(json.trial.grace_days_after_failed_payment) || !Array.isArray(json.plans) || !json.plans.every(validPlan)) throw new ApiContractError("Unexpected /v1/plans response.");
  return json as unknown as PlansOut;
}

const METER_STATES = ["ok", "notice", "stopped"];
function validMeter(m: unknown): m is MeterOut {
  return isRecord(m) && isNum(m.used) && numOrNull(m.allowance) && typeof m.included === "boolean" && isStr(m.state) && METER_STATES.includes(m.state);
}
// "trial_pending" (job DM): a plan chosen before WhatsApp is connected: no end date yet, nothing is charged; the Plan card says "Your {days} days start when WhatsApp is connected" (job DO)
const STATUSES = ["trial_pending", "trialing", "active", "past_due", "cancelled"];
export function parseBilling(json: unknown): BillingOut {
  const ok =
    isRecord(json) &&
    validPlan(json.plan) &&
    (json.subscription === null ||
      (isRecord(json.subscription) &&
        isStr(json.subscription.status) &&
        STATUSES.includes(json.subscription.status) &&
        isStr(json.subscription.plan_id) &&
        strOrNull(json.subscription.trial_ends_at) &&
        strOrNull(json.subscription.current_period_end) &&
        strOrNull(json.subscription.grace_until) &&
        typeof json.subscription.cancel_at_period_end === "boolean")) &&
    isRecord(json.period) &&
    isStr(json.period.end) &&
    /^\d{4}-\d{2}-\d{2}$/.test(json.period.end) &&
    isRecord(json.usage) &&
    validMeter(json.usage.call_minutes) &&
    validMeter(json.usage.whatsapp_messages) &&
    typeof json.can_start_trial === "boolean" &&
    (json.access === "full" || json.access === "read_only") &&
    strOrNull(json.read_only_since) &&
    strOrNull(json.delete_on) &&
    (json.data_days_left === undefined || numOrNull(json.data_days_left));
  if (!ok) throw new ApiContractError("Unexpected billing response.");
  return json as unknown as BillingOut;
}

/** What a meter includes: nothing (the plan leaves it out), no ceiling (pay as you go) or a count. */
const includedOf = (m: MeterOut): number | null => (m.included ? m.allowance : 0);

/** The API's answer as the screens read it. A cancelled subscription that never paid (its trial was cancelled) is "cancelled inside the trial". */
export function toWorkspacePlan(b: BillingOut): WorkspacePlan {
  const sub = b.subscription;
  const cancelledInTrial = sub?.status === "cancelled" && !!sub.trial_ends_at && !sub.current_period_end;
  return {
    planId: sub ? sub.plan_id : null,
    state: sub ? sub.status : "none",
    trialEndsAt: sub && (sub.status === "trialing" || cancelledInTrial) ? (sub.trial_ends_at ?? null) : null,
    cancelledInTrial,
    cancelAtPeriodEnd: !!sub && sub.cancel_at_period_end && (sub.status === "active" || sub.status === "past_due"),
    graceUntil: sub?.grace_until ?? null,
    periodEndsAt: `${b.period.end}T12:00:00+05:30`,
    canStartTrial: b.can_start_trial,
    canResume: b.can_resume === true,
    usage: { minutes: b.usage.call_minutes.used, messages: b.usage.whatsapp_messages.used },
    included: { minutes: includedOf(b.usage.call_minutes), messages: includedOf(b.usage.whatsapp_messages) },
    paymentMethod: sub?.payment_method_on_file ? "test_ok" : "none",
    access: b.access,
    readOnlySince: b.read_only_since ?? null,
    deleteOn: b.delete_on ?? null,
    dataDaysLeft: b.data_days_left ?? null,
  };
}

const tenantPath = (c: PlanCtx): string => `/v1/tenants/${encodeURIComponent(c.tenantId)}/billing`;
export const getPlans = async (c: PlanCtx): Promise<PlansOut> => parsePlans(await apiRequest("/v1/plans", c.token));
export const getBilling = async (c: PlanCtx): Promise<BillingOut> => parseBilling(await apiRequest(tenantPath(c), c.token));
export const postTrial = async (c: PlanCtx, planId: string, checkoutRef: string): Promise<BillingOut> =>
  parseBilling(await apiRequest(`${tenantPath(c)}/trial`, c.token, { method: "POST", body: JSON.stringify({ plan_id: planId, checkout_ref: checkoutRef }) }));
/** Pay again after a lapse: a paid plan starts at once, no new trial (the Owner, with the second factor). */
export const postResume = async (c: PlanCtx, planId: string, checkoutRef: string): Promise<BillingOut> =>
  parseBilling(await apiRequest(`${tenantPath(c)}/resume`, c.token, { method: "POST", body: JSON.stringify({ plan_id: planId, checkout_ref: checkoutRef }) }));
export const postCancel = async (c: PlanCtx): Promise<BillingOut> => parseBilling(await apiRequest(`${tenantPath(c)}/cancel`, c.token, { method: "POST", body: JSON.stringify({}) }));

/**
 * What `POST /billing/checkout` answers (C1, #544): the provider, and for Razorpay the PUBLIC key id and the subscription the browser's Checkout will authorise. The fake provider has no key and no subscription. `amountPaise` is null when the plan has no price. It never holds a secret.
 */
export type Checkout = { provider: "razorpay" | "cashfree" | "fake"; keyId: string | null; subscriptionId: string | null; /** Cashfree (the contract this screen expects; C1 to confirm): the order and its payment session */ orderId?: string | null; paymentSessionId?: string | null; mode?: "test" | "live"; planId: string; amountPaise: number | null; currency: "INR" };
const CF_ID = /^[A-Za-z0-9_-]{4,80}$/;
const RZP_ID = /^[A-Za-z0-9_]{6,64}$/;
export function parseCheckout(json: unknown): Checkout {
  if (!isRecord(json) || (json.provider !== "razorpay" && json.provider !== "cashfree" && json.provider !== "fake") || !isStr(json.plan_id) || json.currency !== "INR") throw new ApiContractError("Unexpected checkout in a response.");
  if (json.provider === "cashfree") {
    const oid = json.order_id ?? null;
    const sid = json.payment_session_id ?? null;
    const amt = json.amount_paise ?? null;
    if (!isStr(oid) || !CF_ID.test(oid) || !isStr(sid) || sid.length < 4 || sid.length > 400 || (amt !== null && (!isNum(amt) || !Number.isInteger(amt) || amt < 0))) throw new ApiContractError("Unexpected checkout in a response.");
    return { provider: "cashfree", keyId: null, subscriptionId: null, orderId: oid, paymentSessionId: sid, mode: json.mode === "live" ? "live" : "test", planId: json.plan_id, amountPaise: amt as number | null, currency: "INR" };
  }
  const key = json.key_id ?? null;
  const sub = json.subscription_id ?? null;
  if (json.provider === "razorpay" && (!isStr(key) || !RZP_ID.test(key) || !isStr(sub) || !RZP_ID.test(sub))) throw new ApiContractError("Unexpected checkout in a response.");
  if (json.provider === "razorpay" && !(key as string).startsWith("rzp_test_")) throw new ApiContractError("Unexpected checkout in a response."); // TEST mode only: a live key is never used by these screens
  const amount = json.amount_paise ?? null;
  if (amount !== null && (!isNum(amount) || !Number.isInteger(amount) || amount < 0)) throw new ApiContractError("Unexpected checkout in a response.");
  return { provider: json.provider, keyId: json.provider === "razorpay" ? (key as string) : null, subscriptionId: json.provider === "razorpay" ? (sub as string) : null, planId: json.plan_id, amountPaise: amount as number | null, currency: "INR" };
}
/** Owner only (the API says). A session for the browser's Checkout; nothing is charged by asking. */
export const postCheckout = async (c: PlanCtx, planId: string): Promise<Checkout> =>
  parseCheckout(await apiRequest(`${tenantPath(c)}/checkout`, c.token, { method: "POST", body: JSON.stringify({ plan_id: planId }) }));

/** What the browser's Checkout returns, joined as C1's `checkout_ref` ("<subscription_id>.<payment_id>.<signature>", the signature 64 hex characters). */
/** What a Cashfree plan purchase joins as `checkout_ref`: "cf:" and the order id (Cashfree has no browser signature; the server asks Cashfree). */
export const CASHFREE_REF = /^cf:[A-Za-z0-9_-]{4,80}$/;
export const RAZORPAY_REF = /^sub_[A-Za-z0-9]{6,40}\.pay_[A-Za-z0-9]{6,40}\.[0-9a-f]{64}$/;

/** The test choices the picker offers, and the checkout_ref the fake provider of the API knows each one by. */
export const CHECKOUT_REF: Record<string, string> = { test_ok: "pm_fake_ok", test_fails: "pm_fake_declines_on_renewal", test_declined: "pm_fake_declined" };
