"use client";

import type { Order } from "@/lib/api/credits";

/**
 * Razorpay Checkout for a top-up order (C1's docs/contracts/credits-topup.md): with a public `key_id` Razorpay's own frame opens (the card or UPI detail is typed into Razorpay's frame and never reaches this code); with no key (the API's fake provider on staging) the payment is faked:
 * payment id `pay_fake_...` and signature `sig_fake_ok`, which the API accepts only while its provider is fake. The answer is the three values to confirm with, or why not.
 */
const SRC = "https://checkout.razorpay.com/v1/checkout.js";
type Response = { razorpay_payment_id?: string; razorpay_signature?: string };
type Box = { open: () => void; on?: (e: string, cb: () => void) => void };
type RazorpayCtor = new (o: { key: string; order_id: string; amount: number; currency: string; name: string; description: string; handler: (r: Response) => void; modal: { ondismiss: () => void }; prefill?: Record<string, string> }) => Box;
const razorpay = (): RazorpayCtor | undefined => (window as unknown as { Razorpay?: RazorpayCtor }).Razorpay;
let loading: Promise<RazorpayCtor> | null = null;
function load(): Promise<RazorpayCtor> {
  const have = razorpay();
  if (have) return Promise.resolve(have);
  loading ??= new Promise<RazorpayCtor>((resolve, reject) => {
    const el = document.createElement("script");
    el.src = SRC;
    el.async = true;
    el.onload = () => {
      const r = razorpay();
      if (r) resolve(r);
      else reject(new Error("razorpay"));
    };
    el.onerror = () => {
      loading = null;
      reject(new Error("razorpay"));
    };
    document.head.appendChild(el);
  });
  return loading;
}

export type Paid = { ok: true; paymentId: string; signature: string } | { ok: false; reason: "closed" | "failed" };

/**
 * Cashfree's hosted checkout (C1's docs/contracts/billing-cashfree.md): the order answers `provider: "cashfree"` with a `payment_session_id`. Cashfree's JS is loaded ONLY on this path, from Cashfree's own address ('strict-dynamic' trusts our nonced loader),
 * and opens Cashfree's page in a frame: the payment detail is typed there and never reaches this code. `sandbox` while the API says `test`, `production` otherwise. Cashfree has no browser signature: the confirm route is called with a placeholder and the server asks Cashfree.
 */
// the script address, `Cashfree({ mode })` and `checkout({ paymentSessionId, redirectTarget: "_modal" })` (a popup; the promise answers `{ error }` or `{ redirect }`) are Cashfree's own: https://www.cashfree.com/docs/payments/online/web/redirect and https://www.cashfree.com/docs/payments/online/element/overview (read 27 Nov 2026)
const CASHFREE_SRC = "https://sdk.cashfree.com/js/v3/cashfree.js";
type CashfreeResult = { error?: { message?: string; code?: string }; paymentDetails?: unknown; redirect?: boolean };
type CashfreeBox = { checkout: (o: { paymentSessionId: string; redirectTarget: "_modal" }) => Promise<CashfreeResult | undefined> };
type CashfreeFactory = (o: { mode: "sandbox" | "production" }) => CashfreeBox;
const cashfree = (): CashfreeFactory | undefined => (window as unknown as { Cashfree?: CashfreeFactory }).Cashfree;
let loadingCf: Promise<CashfreeFactory> | null = null;
function loadCashfree(): Promise<CashfreeFactory> {
  const have = cashfree();
  if (have) return Promise.resolve(have);
  loadingCf ??= new Promise<CashfreeFactory>((resolve, reject) => {
    const el = document.createElement("script");
    el.src = CASHFREE_SRC;
    el.async = true;
    el.onload = () => {
      const c = cashfree();
      if (c) resolve(c);
      else reject(new Error("cashfree"));
    };
    el.onerror = () => {
      loadingCf = null;
      reject(new Error("cashfree"));
    };
    document.head.appendChild(el);
  });
  return loadingCf;
}
/** The same hosted checkout for any Cashfree session: a top-up order and a plan purchase. The answer is the placeholders the confirm route takes (Cashfree has no browser signature). */
export async function payCashfree(order: Pick<Order, "orderId" | "mode">, sessionId: string): Promise<Paid> {
  let factory: CashfreeFactory;
  try {
    factory = await loadCashfree();
  } catch {
    return { ok: false, reason: "failed" };
  }
  try {
    const result = await factory({ mode: order.mode === "test" ? "sandbox" : "production" }).checkout({ paymentSessionId: sessionId, redirectTarget: "_modal" });
    if (result?.error) return { ok: false, reason: /clos|abort|drop|cancel|dismiss/i.test(`${result.error.code ?? ""} ${result.error.message ?? ""}`) ? "closed" : "failed" };
    if (result?.paymentDetails || result?.redirect) return { ok: true, paymentId: `cf_${order.orderId}`, signature: "cashfree_no_signature" };
    return { ok: false, reason: "closed" };
  } catch {
    return { ok: false, reason: "failed" };
  }
}

export async function payOrder(order: Pick<Order, "keyId" | "orderId" | "amountPaise" | "name" | "description"> & Partial<Pick<Order, "provider" | "paymentSessionId" | "mode">>): Promise<Paid> {
  if (order.provider === "cashfree" && order.paymentSessionId) return payCashfree({ orderId: order.orderId, mode: order.mode ?? "test" }, order.paymentSessionId);
  if (!order.keyId) return { ok: true, paymentId: `pay_fake_${Math.random().toString(36).slice(2, 12)}`, signature: "sig_fake_ok" };
  let Razorpay: RazorpayCtor;
  try {
    Razorpay = await load();
  } catch {
    return { ok: false, reason: "failed" };
  }
  return new Promise<Paid>((resolve) => {
    try {
      const box = new Razorpay({
        key: order.keyId as string,
        order_id: order.orderId,
        amount: order.amountPaise,
        currency: "INR",
        name: order.name,
        description: order.description,
        handler: (r) => resolve(r.razorpay_payment_id && r.razorpay_signature ? { ok: true, paymentId: r.razorpay_payment_id, signature: r.razorpay_signature } : { ok: false, reason: "failed" }),
        modal: { ondismiss: () => resolve({ ok: false, reason: "closed" }) },
      });
      box.on?.("payment.failed", () => resolve({ ok: false, reason: "failed" }));
      box.open();
    } catch {
      resolve({ ok: false, reason: "failed" });
    }
  });
}
