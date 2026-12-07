import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { MOCK_PRICING } from "@/lib/billing-v6/pricing";
import type { BillingBalance } from "@/lib/billing-v6/balance";
import type { Order } from "@/lib/api/credits";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const payOrder = vi.fn();
vi.mock("@/lib/credits/checkout", () => ({ payOrder: (...a: unknown[]) => payOrder(...a) }));

import { PlanCard, type PlanActions } from "./PlanCard";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("cr.")));
const ORDER: Order = { mode: "test", provider: "cashfree", paymentSessionId: "session_abc", orderId: "order_9", keyId: null, amountPaise: 235882, addedText: "₹1,999", gstText: "₹360", totalText: "₹2,359", name: "Stack19", description: "Pro" };
const balance = (over: Partial<BillingBalance> = {}): BillingBalance => ({ paise: 0, text: "₹0", minutesEstimate: null, planId: null, planName: null, low: false, topupAvailable: true, freeStartGranted: false, freeStartLeftText: null, includedMinutes: null, includedMinutesLeft: null, subscription: null, ...over });
const acts = (over: Partial<PlanActions> = {}): PlanActions => ({ order: vi.fn(async () => ({ ok: true as const, order: ORDER })), confirm: vi.fn(async () => ({ ok: true as const })), cancel: vi.fn(async () => ({ ok: true as const })), first: vi.fn(async () => ({ ok: true as const, order: ORDER })), start: vi.fn(async () => ({ ok: true as const })), ...over });
/** A business with a running plan: it CHANGES plan with an order. */
const running = () => balance({ planId: "payg", planName: "Starter", subscription: { interval: "monthly", status: "active", periodEnd: "2026-12-27", cancelAtPeriodEnd: false } });
const draw = (b: BillingBalance | null, a = acts(), owner = true) => {
  render(<PlanCard pricing={MOCK_PRICING} balance={b} owner={owner} words={words} actions={a} />);
  return a;
};
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("Your plan on the Billing page", () => {
  it("shows the three plans with their prices and the GST note, and says there is no plan yet", () => {
    draw(balance());
    expect(screen.getByText("Right now you pay as you go: ₹5 a minute from your balance. Choose a plan to add a business number and included minutes.")).toBeInTheDocument();
    // the current state is marked on its own line above the cards: balance only, "You are here"
    const here = document.querySelector("[data-part=plan-balance-only]") as HTMLElement;
    expect(here).toHaveTextContent("Pay as you go (balance only)");
    expect(within(here).getByText("You are here")).toBeInTheDocument();
    expect(document.querySelector("[data-part=plan-current-tag]")).toBeNull();
    for (const [id, price] of [["payg", "₹499 a month"], ["sales_assistant", "₹1,999 a month"], ["sales_lead_finder", "₹5,999 a month"]]) {
      const li = document.querySelector(`[data-plan="${id}"]`) as HTMLElement;
      expect(within(li).getByText(price)).toBeInTheDocument();
      expect(within(li).getByText("+18% GST on invoices")).toBeInTheDocument();
      expect(within(li).getByRole("button", { name: "Choose plan" })).toBeEnabled();
    }
  });
  it("marks the current plan and its renewal, and offers the cancel at the end of the period", async () => {
    const a = draw(balance({ planId: "sales_assistant", planName: "Pro", subscription: { interval: "monthly", status: "active", periodEnd: "2026-12-27", cancelAtPeriodEnd: false } }));
    expect(screen.getByText(/You are on Pro\./)).toHaveTextContent("Renews on 27 Dec 2026");
    expect(document.body.textContent).not.toContain("2026-12-27"); // never the stored text
    const mine = document.querySelector('[data-plan="sales_assistant"]') as HTMLElement;
    expect(within(mine).getByText("Current plan")).toBeInTheDocument();
    const manage = within(mine).getByRole("link", { name: "Manage" });
    expect(manage).toHaveAttribute("href", "#cr-plan-cancel"); // the running plan's own controls
    expect(within(mine).queryByRole("button")).toBeNull();
    expect(document.querySelector("[data-part=plan-balance-only]")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cancel at the end of the period" }));
    await waitFor(() => expect(a.cancel).toHaveBeenCalled());
    expect(await screen.findByRole("status")).toHaveTextContent("Your plan runs until the end of the period");
  });
  it("Choose plan makes the plan order, opens the checkout with it (Cashfree), confirms with what it returned and refreshes", async () => {
    payOrder.mockResolvedValue({ ok: true, paymentId: "cf_order_9", signature: "cashfree_no_signature" });
    const a = draw(running());
    fireEvent.click(within(document.querySelector('[data-plan="sales_assistant"]') as HTMLElement).getByRole("button", { name: "Choose plan" }));
    await waitFor(() => expect(a.confirm).toHaveBeenCalledWith("order_9", "cf_order_9", "cashfree_no_signature"));
    expect(a.order).toHaveBeenCalledWith("sales_assistant", "Pro");
    expect(payOrder).toHaveBeenCalledWith(ORDER);
    expect(refresh).toHaveBeenCalled();
    expect(await screen.findByRole("status")).toHaveTextContent("Done. You are on Pro.");
  });
  it("a closed Cashfree checkout: the server is asked (the payment may have gone through); no payment there = said plainly, with 'Check the payment', and another plan can still be chosen; a refused order says it could not", async () => {
    payOrder.mockResolvedValue({ ok: false, reason: "closed" });
    const a = draw(running(), acts({ confirm: vi.fn(async () => ({ ok: false as const, error: "not_verified" as const })) }));
    fireEvent.click(within(document.querySelector('[data-plan="sales_lead_finder"]') as HTMLElement).getByRole("button", { name: "Choose plan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("we see no payment yet");
    expect(a.confirm).toHaveBeenCalledWith("order_9", "cf_order_9", "cashfree_no_signature");
    expect(screen.getByRole("button", { name: "Check the payment" })).toBeEnabled();
    for (const b of screen.getAllByRole("button", { name: "Choose plan" })) expect(b).toBeEnabled();
    cleanup();
    draw(running(), acts({ order: vi.fn(async () => ({ ok: false as const, error: "unavailable" as const })) }));
    fireEvent.click(within(document.querySelector('[data-plan="sales_lead_finder"]') as HTMLElement).getByRole("button", { name: "Choose plan" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
  it("a plan change paid in the window but not confirmed: no other plan can be bought meanwhile, and 'Check the payment' asks again until it is", async () => {
    payOrder.mockResolvedValue({ ok: true, paymentId: "pay_1", signature: "sig_1" });
    const confirm = vi.fn().mockResolvedValueOnce({ ok: false, error: "not_verified" }).mockResolvedValue({ ok: true });
    const a = draw(running(), acts({ confirm }));
    fireEvent.click(within(document.querySelector('[data-plan="sales_assistant"]') as HTMLElement).getByRole("button", { name: "Choose plan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Do not pay again.");
    for (const b of screen.getAllByRole("button", { name: "Choose plan" })) expect(b).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Check the payment" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Done.");
    expect(confirm.mock.calls).toEqual([["order_9", "pay_1", "sig_1"], ["order_9", "pay_1", "sig_1"]]);
    expect(a.order).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: "Check the payment" })).toBeNull();
  });
  it("when the API asks for the billing state first, it says so with a way there, and nothing is paid", async () => {
    payOrder.mockClear();
    render(<PlanCard pricing={MOCK_PRICING} balance={running()} owner words={words} actions={acts({ order: vi.fn(async () => ({ ok: false as const, error: "billing_state" as const })) })} detailsHref="/b/billing?tab=details" />);
    fireEvent.click(within(document.querySelector('[data-plan="sales_lead_finder"]') as HTMLElement).getByRole("button", { name: "Choose plan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("choose your state in Billing details");
    expect(screen.getByRole("link", { name: "Open Billing details" })).toHaveAttribute("href", "/b/billing?tab=details");
    expect(payOrder).not.toHaveBeenCalled();
  });
  describe("the FIRST plan: a business with no plan can buy one (release blocker, 30 Nov 2026)", () => {
    const pick = (id: string) => fireEvent.click(within(document.querySelector(`[data-plan="${id}"]`) as HTMLElement).getByRole("button", { name: "Choose plan" }));
    it.each([
      ["no subscription (plan_id says payg then, and is not believed)", balance({ planId: "payg", planName: "Starter" })],
      ["a cancelled one", balance({ planId: "payg", subscription: { interval: "monthly", status: "cancelled", periodEnd: "2026-11-01", cancelAtPeriodEnd: true } })],
    ])("with %s every plan can be chosen, none is 'yours', and there is nothing to cancel", (_n, b) => {
      draw(b);
      expect(screen.getByText("Right now you pay as you go: ₹5 a minute from your balance. Choose a plan to add a business number and included minutes.")).toBeInTheDocument();
    // the current state is marked on its own line above the cards: balance only, "You are here"
    const here = document.querySelector("[data-part=plan-balance-only]") as HTMLElement;
    expect(here).toHaveTextContent("Pay as you go (balance only)");
    expect(within(here).getByText("You are here")).toBeInTheDocument();
    expect(document.querySelector("[data-part=plan-current-tag]")).toBeNull();
      expect(screen.getAllByRole("button", { name: "Choose plan" })).toHaveLength(3);
      expect(screen.queryByRole("button", { name: "Cancel at the end of the period" })).toBeNull();
    });
    it("makes the first-plan checkout (never a plan change), pays it, then starts the plan with the same order", async () => {
      payOrder.mockResolvedValue({ ok: true, paymentId: "cf_order_9", signature: "cashfree_no_signature" });
      const a = draw(balance());
      pick("payg");
      await waitFor(() => expect(a.start).toHaveBeenCalledWith("payg", "order_9", "cashfree"));
      expect(a.first).toHaveBeenCalledWith("payg", expect.any(String));
      expect(a.order).not.toHaveBeenCalled();
      expect(a.confirm).not.toHaveBeenCalled();
      expect(await screen.findByRole("status")).toHaveTextContent("Done.");
      expect(refresh).toHaveBeenCalled();
      expect(screen.queryByRole("button", { name: "Check the payment" })).toBeNull();
    });
    it("asks the server even when the popup closed with an error (the payment may have gone through): paid there = the plan starts", async () => {
      payOrder.mockResolvedValue({ ok: false, reason: "failed" });
      const a = draw(balance());
      pick("payg");
      await waitFor(() => expect(a.start).toHaveBeenCalled());
      expect(await screen.findByRole("status")).toHaveTextContent("Done.");
    });
    it("not paid: says nothing started, and 'Check the payment' asks again with the same order without paying again", async () => {
      payOrder.mockResolvedValue({ ok: true, paymentId: "p", signature: "s" });
      const start = vi.fn().mockResolvedValueOnce({ ok: false, error: "not_verified" }).mockResolvedValue({ ok: true });
      const a = draw(balance(), acts({ start }));
      pick("payg");
      expect(await screen.findByRole("alert")).toHaveTextContent("the plan has not started yet");
      payOrder.mockClear();
      fireEvent.click(screen.getByRole("button", { name: "Check the payment" }));
      expect(await screen.findByRole("status")).toHaveTextContent("Done.");
      expect(start.mock.calls).toEqual([["payg", "order_9", "cashfree"], ["payg", "order_9", "cashfree"]]);
      expect(a.first).toHaveBeenCalledTimes(1);
      expect(payOrder).not.toHaveBeenCalled();
    });
    it("a first plan paid but not confirmed holds every plan; one whose window closed does not, and neither is told 'nothing was charged'", async () => {
      payOrder.mockResolvedValue({ ok: true, paymentId: "p", signature: "s" });
      draw(balance(), acts({ start: vi.fn(async () => ({ ok: false as const, error: "not_verified" as const })) }));
      pick("payg");
      expect(await screen.findByRole("alert")).toHaveTextContent("the plan has not started yet");
      for (const b of screen.getAllByRole("button", { name: "Choose plan" })) expect(b).toBeDisabled();
      cleanup();
      payOrder.mockResolvedValue({ ok: false, reason: "closed" });
      const start = vi.fn(async () => ({ ok: false as const, error: "not_verified" as const }));
      draw(balance(), acts({ start }));
      pick("payg");
      expect(await screen.findByRole("alert")).toHaveTextContent("we see no payment yet");
      for (const b of screen.getAllByRole("button", { name: "Choose plan" })) expect(b).toBeEnabled();
      fireEvent.click(screen.getByRole("button", { name: "Check the payment" }));
      await waitFor(() => expect(start).toHaveBeenCalledTimes(2));
      expect(await screen.findByRole("alert")).toHaveTextContent("we see no payment yet");
      expect(screen.queryByText(/Nothing was charged/)).toBeNull();
      for (const b of screen.getAllByRole("button", { name: "Choose plan" })) expect(b).toBeEnabled();
    });
    it.each(["closed", "failed"] as const)("when the provider could not be asked after a window that %s, it says so, says not to pay again, and no plan can be bought meanwhile", async (reason) => {
      payOrder.mockResolvedValue({ ok: false, reason });
      draw(balance(), acts({ start: vi.fn(async () => ({ ok: false as const, error: "unchecked" as const })) }));
      pick("payg");
      expect(await screen.findByRole("alert")).toHaveTextContent("We could not check the payment just now. If money left your account, do not pay again");
      for (const b of screen.getAllByRole("button", { name: "Choose plan" })) expect(b).toBeDisabled();
      expect(screen.getByRole("button", { name: "Check the payment" })).toBeEnabled();
    });
    it("asks for the two-step code and for the billing state in plain words", async () => {
      payOrder.mockResolvedValue({ ok: true, paymentId: "p", signature: "s" });
      draw(balance(), acts({ start: vi.fn(async () => ({ ok: false as const, error: "mfa" as const })) }));
      pick("payg");
      expect(await screen.findByRole("alert")).toHaveTextContent("two-step code");
      expect(screen.getByRole("button", { name: "Check the payment" })).toBeInTheDocument();
      cleanup();
      payOrder.mockClear();
      draw(balance(), acts({ first: vi.fn(async () => ({ ok: false as const, error: "billing_state" as const })) }));
      pick("payg");
      expect(await screen.findByRole("alert")).toHaveTextContent("choose your state in Billing details");
      expect(payOrder).not.toHaveBeenCalled();
    });
  });
  it("a member who is not the owner sees the plans but no buttons", () => {
    draw(balance(), acts(), false);
    expect(screen.queryByRole("button", { name: "Choose plan" })).toBeNull();
  });
});
