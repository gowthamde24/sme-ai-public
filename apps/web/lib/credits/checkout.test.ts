import { afterEach, describe, expect, it, vi } from "vitest";

import { payOrder } from "./checkout";

/** Cashfree's hosted checkout (C1's docs/contracts/billing-cashfree.md) is opened only for an order that says `provider: "cashfree"` with a payment session; everything else is the Razorpay path as it was. */
const order = { keyId: null, orderId: "order_1", amountPaise: 50000, name: "Stack19", description: "Credits" };
afterEach(() => {
  delete (window as unknown as { Cashfree?: unknown }).Cashfree;
  document.head.innerHTML = "";
  vi.restoreAllMocks();
});
const withCashfree = (checkout: (o: unknown) => Promise<unknown>) => {
  const factory = vi.fn(() => ({ checkout }));
  (window as unknown as { Cashfree?: unknown }).Cashfree = factory;
  return factory;
};

describe("payOrder with Cashfree", () => {
  it("opens the hosted checkout with the payment session, in sandbox while the order is test, and answers with placeholders for the confirm route", async () => {
    const checkout = vi.fn(async () => ({ paymentDetails: { paymentMessage: "ok" } }));
    const factory = withCashfree(checkout);
    const out = await payOrder({ ...order, provider: "cashfree", paymentSessionId: "session_abc", mode: "test" });
    expect(factory).toHaveBeenCalledWith({ mode: "sandbox" });
    expect(checkout).toHaveBeenCalledWith({ paymentSessionId: "session_abc", redirectTarget: "_modal" });
    expect(out).toEqual({ ok: true, paymentId: "cf_order_1", signature: "cashfree_no_signature" });
  });
  it("uses production when the order is live", async () => {
    const factory = withCashfree(async () => ({ redirect: true }));
    await payOrder({ ...order, provider: "cashfree", paymentSessionId: "s", mode: "live" });
    expect(factory).toHaveBeenCalledWith({ mode: "production" });
  });
  it("a closed window is 'closed' and a refused payment is 'failed'", async () => {
    withCashfree(async () => ({ error: { code: "payment_aborted", message: "user closed the window" } }));
    expect(await payOrder({ ...order, provider: "cashfree", paymentSessionId: "s", mode: "test" })).toEqual({ ok: false, reason: "closed" });
    delete (window as unknown as { Cashfree?: unknown }).Cashfree;
    withCashfree(async () => ({ error: { code: "card_declined", message: "The card was declined" } }));
    expect(await payOrder({ ...order, provider: "cashfree", paymentSessionId: "s", mode: "test" })).toEqual({ ok: false, reason: "failed" });
  });
  it("a throw while opening is 'failed'", async () => {
    withCashfree(async () => {
      throw new Error("x");
    });
    expect(await payOrder({ ...order, provider: "cashfree", paymentSessionId: "s", mode: "test" })).toEqual({ ok: false, reason: "failed" });
  });
});

describe("payOrder without Cashfree (unchanged)", () => {
  it("the fake provider (no key) answers with the fake payment and never loads Cashfree", async () => {
    const out = await payOrder({ ...order, provider: "razorpay" });
    expect(out).toMatchObject({ ok: true, signature: "sig_fake_ok" });
    expect(document.head.querySelector('script[src*="cashfree"]')).toBeNull();
  });
  it("a cashfree order with no payment session does not open Cashfree", async () => {
    const out = await payOrder({ ...order, provider: "cashfree", paymentSessionId: null });
    expect(out).toMatchObject({ ok: true, signature: "sig_fake_ok" });
  });
});
