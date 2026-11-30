import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("./client", async (real) => ({ ...(await real<typeof import("./client")>()), apiRequest: h.request }));

import { createFirstPlanOrder, parseFirstPlanOrder, startPlan } from "./credits";

const T = "11111111-1111-4111-8111-111111111111";
const CF = { provider: "cashfree", order_id: "order_77", payment_session_id: "session_x", mode: "test", plan_id: "payg", interval: "monthly", amount_paise: 58882, currency: "INR", amount_text: "₹499", gst_text: "₹90", total_text: "₹589", key_id: null, subscription_id: null };

describe("the first plan's calls (C1's billing-cashfree contract)", () => {
  beforeEach(() => vi.clearAllMocks());
  it("makes the checkout and starts the plan with checkout_ref cf:<order>", async () => {
    h.request.mockResolvedValueOnce(CF).mockResolvedValueOnce({});
    const order = await createFirstPlanOrder("tok", T, "payg", "Starter");
    expect(order).toMatchObject({ provider: "cashfree", orderId: "order_77", paymentSessionId: "session_x", mode: "test", amountPaise: 58882 });
    await startPlan("tok", T, "payg", `cf:${order.orderId}`);
    expect(h.request.mock.calls.map((c) => [c[0], JSON.parse(c[2].body)])).toEqual([
      [`/v1/tenants/${T}/billing/subscription-checkout`, { plan_id: "payg", interval: "monthly" }],
      [`/v1/tenants/${T}/billing/subscribe`, { plan_id: "payg", interval: "monthly", checkout_ref: "cf:order_77" }],
    ]);
  });
  it("takes the fake provider (no order id), and refuses a checkout it cannot open", () => {
    expect(parseFirstPlanOrder({ ...CF, provider: "fake", order_id: null, payment_session_id: null }, "Starter")).toMatchObject({ provider: "fake", orderId: "fake" });
    for (const bad of [{ ...CF, provider: "razorpay" }, { ...CF, payment_session_id: null }, { ...CF, order_id: null }]) expect(() => parseFirstPlanOrder(bad, "Starter")).toThrow();
  });
});
