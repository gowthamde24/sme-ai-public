"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { cancelPlan, confirmOrder, confirmPlanOrder, createFirstPlanOrder, createOrder, createPlanOrder, failOrder, failOf, getStatement, checkPayments, rangeOf, startPlan, type CreditsFail, type Order, type StartFail, type Statement } from "@/lib/api/credits";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { payerPhone } from "@/lib/credits/payer-phone";
import { statementInWords } from "@/lib/credits/statement-words";

/**
 * The moves of the credits screens (flag CREDITS_SCREENS; C1's docs/contracts/credits-topup.md): make a top-up order (Owner; whole rupees 100 to 1,00,000), confirm it with Razorpay's payment id and signature (the server checks the signature; safe to repeat), record
 * why a checkout did not finish, and read earlier statement lines. Each answer is a closed word the screen draws in plain language.
 */
async function owner(tenantId: string): Promise<{ token: string } | CreditsFail> {
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "unavailable" };
  const user = await requireUser();
  try {
    if ((await fetchTenant(user.accessToken, tenantId)).role !== "owner") return { ok: false, error: "forbidden" };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "unavailable" };
  }
  return { token: user.accessToken };
}
const isFail = (v: { token: string } | CreditsFail): v is CreditsFail => "ok" in v;

/** `phone`: the optional "Mobile for the payment page" (lib/credits/payer-phone.ts); passed on to the payment page, never kept here. */
export async function createTopupAction(tenantId: string, amountRupees: unknown, phone?: unknown): Promise<{ ok: true; order: Order } | CreditsFail> {
  const who = await owner(tenantId);
  if (isFail(who)) return who;
  if (typeof amountRupees !== "number" || !Number.isInteger(amountRupees) || amountRupees < 100 || amountRupees > 100_000) return { ok: false, error: "amount" };
  const mobile = payerPhone(phone);
  if (mobile === null) return { ok: false, error: "phone" };
  try {
    return { ok: true, order: await createOrder(who.token, tenantId, amountRupees, mobile) };
  } catch (error) {
    return failOf(error);
  }
}
/** What a confirm refusal means for the money: see StartFail in lib/api/credits.ts. null = not about the payment itself. */
function paymentAnswer(error: unknown): StartFail | null {
  if (!(error instanceof ApiRequestError)) return null;
  if (error.status === 503 && error.code === "payment_check_unavailable") return { ok: false, error: "unchecked" };
  return error.status === 402 ? { ok: false, error: "not_verified" } : null;
}
/** 402 = the provider shows no payment for this order yet: its own answer (`not_verified`), never "could not do that". */
export async function confirmTopupAction(tenantId: string, orderId: unknown, paymentId: unknown, signature: unknown): Promise<{ ok: true; addedText: string } | StartFail> {
  const who = await owner(tenantId);
  if (isFail(who)) return who;
  if (typeof orderId !== "string" || typeof paymentId !== "string" || typeof signature !== "string" || orderId.length > 80 || paymentId.length > 80 || signature.length > 200) return { ok: false, error: "unavailable" };
  try {
    const r = await confirmOrder(who.token, tenantId, orderId, paymentId, signature);
    revalidatePath(`/app/tenants/${tenantId}/billing`);
    return { ok: true, addedText: r.addedText };
  } catch (error) {
    return paymentAnswer(error) ?? failOf(error);
  }
}
export async function failTopupAction(tenantId: string, orderId: unknown, reason: unknown): Promise<void> {
  const who = await owner(tenantId);
  if (isFail(who) || typeof orderId !== "string" || orderId.length > 80) return;
  try {
    await failOrder(who.token, tenantId, orderId, reason === "dismissed" || reason === "cancelled" ? reason : "failed");
  } catch {
    // only a record of why: never shown
  }
}
/** The same, for a chosen period (two dates): the cursor is only valid with the period it came from, so the page binds the period it drew. */
export async function loadStatementRangeAction(tenantId: string, from: unknown, to: unknown, before: unknown): Promise<{ ok: true; statement: Statement } | CreditsFail> {
  const range = rangeOf(from, to);
  if (!isCanonicalUuid(tenantId) || !range) return { ok: false, error: "unavailable" };
  const user = await requireUser();
  try {
    return { ok: true, statement: await statementInWords(await getStatement(user.accessToken, tenantId, typeof before === "string" && before.length <= 80 ? before : null, range)) };
  } catch (error) {
    return failOf(error);
  }
}

export async function loadStatementAction(tenantId: string, before: unknown): Promise<{ ok: true; statement: Statement } | CreditsFail> {
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "unavailable" };
  const user = await requireUser();
  try {
    return { ok: true, statement: await statementInWords(await getStatement(user.accessToken, tenantId, typeof before === "string" && before.length <= 80 ? before : null)) };
  } catch (error) {
    return failOf(error);
  }
}

/** A plan purchase or change (Owner): the order for the chosen plan; the browser pays it (Cashfree or Razorpay), then `confirmPlanAction`. */
export async function createPlanOrderAction(tenantId: string, planId: unknown, planName: unknown): Promise<{ ok: true; order: Order } | CreditsFail> {
  const who = await owner(tenantId);
  if (isFail(who)) return who;
  if (typeof planId !== "string" || !/^[a-z0-9_]{2,40}$/.test(planId) || typeof planName !== "string" || planName.length > 60) return { ok: false, error: "unavailable" };
  try {
    return { ok: true, order: await createPlanOrder(who.token, tenantId, planId, planName) };
  } catch (error) {
    return failOf(error);
  }
}
export async function confirmPlanAction(tenantId: string, orderId: unknown, paymentId: unknown, signature: unknown): Promise<{ ok: true } | StartFail> {
  const who = await owner(tenantId);
  if (isFail(who)) return who;
  if (typeof orderId !== "string" || typeof paymentId !== "string" || typeof signature !== "string" || orderId.length > 80 || paymentId.length > 80 || signature.length > 200) return { ok: false, error: "unavailable" };
  try {
    await confirmPlanOrder(who.token, tenantId, orderId, paymentId, signature);
    revalidatePath(`/app/tenants/${tenantId}/billing`);
    return { ok: true };
  } catch (error) {
    return paymentAnswer(error) ?? failOf(error);
  }
}
/** The first plan (Owner): what the browser pays. Then `startPlanAction` with the checkout's reference. */
export async function createFirstPlanOrderAction(tenantId: string, planId: unknown, planName: unknown): Promise<{ ok: true; order: Order } | CreditsFail> {
  const who = await owner(tenantId);
  if (isFail(who)) return who;
  if (typeof planId !== "string" || !/^[a-z0-9_]{2,40}$/.test(planId) || typeof planName !== "string" || planName.length > 60) return { ok: false, error: "unavailable" };
  try {
    return { ok: true, order: await createFirstPlanOrder(who.token, tenantId, planId, planName) };
  } catch (error) {
    const out = failOf(error);
    return out.error === "amount" ? { ok: false, error: "unavailable" } : out; // (a 422 here is an unknown plan, not an amount)
  }
}
/** Starts the plan once the provider says the checkout is paid (the API asks it): 402 = not paid, nothing started. Safe to repeat. Owner, with the second factor where on. */
export async function startPlanAction(tenantId: string, planId: unknown, orderId: unknown, provider: unknown): Promise<{ ok: true } | StartFail> {
  const who = await owner(tenantId);
  if (isFail(who)) return who;
  if (typeof planId !== "string" || !/^[a-z0-9_]{2,40}$/.test(planId) || typeof orderId !== "string" || !/^[A-Za-z0-9_-]{1,80}$/.test(orderId) || (provider !== "cashfree" && provider !== "fake")) return { ok: false, error: "unavailable" };
  try {
    await startPlan(who.token, tenantId, planId, provider === "cashfree" ? `cf:${orderId}` : "pm_fake_ok"); // (the API's fake provider accepts exactly this test reference)
    revalidatePath(`/app/tenants/${tenantId}/billing`);
    return { ok: true };
  } catch (error) {
    const answer = paymentAnswer(error);
    if (answer) return answer;
    const out = failOf(error);
    return out.error === "amount" ? { ok: false, error: "unavailable" } : out;
  }
}
/** Cancel at the end of the period (Owner): the plan keeps running until then. */
export async function cancelPlanAction(tenantId: string): Promise<{ ok: true } | CreditsFail> {
  const who = await owner(tenantId);
  if (isFail(who)) return who;
  try {
    await cancelPlan(who.token, tenantId);
    revalidatePath(`/app/tenants/${tenantId}/billing`);
    return { ok: true };
  } catch (error) {
    return failOf(error);
  }
}

/**
 * "Check my payments" (Owner): a plain form on the Statement tab, no script. It asks the API to look up this workspace's open payments at the payment provider and settle the paid ones, then goes back to the tab with the
 * counts in the address (`?check=ok&c=&s=&f=`), or `?check=unconfirmed` when the server or the line failed (a payment MAY have been settled: the tab says so and shows the statement as it is now). Pressing again is safe.
 */
export async function checkPaymentsAction(tenantId: string): Promise<void> {
  if (!isCanonicalUuid(tenantId)) redirect("/app");
  const back = `/app/tenants/${tenantId}/billing?tab=statement`;
  const who = await owner(tenantId);
  if (isFail(who)) redirect(`${back}&check=forbidden`);
  let result = "unconfirmed";
  try {
    const out = await checkPayments(who.token, tenantId);
    if (out) result = `ok&c=${out.checked}&s=${out.settled}&f=${out.failed}`;
    revalidatePath(`/app/tenants/${tenantId}/billing`);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
  }
  redirect(`${back}&check=${result}`);
}

