import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Order, Statement as StatementData, TopupOptions } from "@/lib/api/credits";

import { AddCredits } from "./AddCredits";
import { LowBalance } from "./LowBalance";
import { Statement } from "./Statement";

const payOrder = vi.hoisted(() => vi.fn());
vi.mock("@/lib/credits/checkout", async (original) => {
  const real = await original<typeof import("@/lib/credits/checkout")>();
  payOrder.mockImplementation(real.payOrder); // the real fake-payment path unless a test says otherwise
  return { ...real, payOrder };
});
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));
afterEach(() => {
  cleanup();
  refresh.mockClear();
});
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("cr.")));
const OPTIONS: TopupOptions = { gstPercent: 18, customMin: 100, customMax: 100000, mode: "fake", checkoutReady: true, presets: [500, 1000, 2000, 5000].map((r) => ({ addedPaise: r * 100, gstPaise: r * 18, totalPaise: r * 118, addedText: `₹${r.toLocaleString("en-IN")}`, gstText: "", totalText: "" })) };
const ORDER: Order = { mode: "fake", provider: "fake", paymentSessionId: null, orderId: "order_1", keyId: null, amountPaise: 118000, addedText: "₹1,000", gstText: "₹180", totalText: "₹1,180", name: "Shop", description: "Credits" };

describe("Add credits: the sheet can always be left (owner, 5 Dec 2026: no trapped dialogs)", () => {
  it("Escape closes the sheet; so does its Close button", () => {
    render(<AddCredits options={OPTIONS} words={words} actions={{ create: vi.fn(), confirm: vi.fn(), fail: vi.fn() }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Close" })[0]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("Add credits", () => {
  it("shows credits, GST and the total as three lines for the chosen amount, and says it is a test", () => {
    render(<AddCredits options={OPTIONS} words={words} actions={{ create: vi.fn(), confirm: vi.fn(), fail: vi.fn() }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    const sum = document.querySelector('[data-part="topup-sum"]') as HTMLElement;
    expect(within(sum).getByText("₹1,000")).toBeInTheDocument(); // the second preset is the default
    expect(within(sum).getByText("₹180")).toBeInTheDocument();
    expect(within(sum).getByText("₹1,180")).toBeInTheDocument();
    expect(screen.getByText("This is a test: no money moves.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Another amount/), { target: { value: "333" } });
    expect(within(sum).getByText("₹59.94")).toBeInTheDocument(); // 18% rounded half up to the paisa
    expect(within(sum).getByText("₹392.94")).toBeInTheDocument();
  });
  it("pays: makes the order, the fake payment, confirms it once, says what was added and reads the page again", async () => {
    const create = vi.fn(async () => ({ ok: true as const, order: ORDER }));
    const confirm = vi.fn(async () => ({ ok: true as const, addedText: "₹1,000" }));
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm, fail: vi.fn() }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith(1000, ""));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    const [order, pay, sig] = confirm.mock.calls[0] as unknown as [string, string, string];
    expect(order).toBe("order_1");
    expect(pay).toMatch(/^pay_fake_/);
    expect(sig).toBe("sig_fake_ok");
    expect(await screen.findByText("Done. ₹1,000 added to your balance.")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
  });
  it("the optional mobile for the payment page: says why it is asked, is sent as 10 digits, and leaves the credits, GST and Pay lines as they were", async () => {
    const create = vi.fn(async () => ({ ok: true as const, order: ORDER }));
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm: vi.fn(async () => ({ ok: true as const, addedText: "₹1,000" })), fail: vi.fn() }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    const field = screen.getByLabelText("Mobile for the payment page (optional)");
    expect(field).not.toBeRequired();
    expect(field).toHaveAccessibleDescription("So the payment page can pre-fill your number. We don't save it.");
    fireEvent.change(field, { target: { value: "+91 98480-22338" } });
    const sum = screen.getByRole("dialog").querySelector('[data-part="topup-sum"]') as HTMLElement;
    expect(within(sum).getByText("₹1,000")).toBeInTheDocument();
    expect(within(sum).getByText("₹180")).toBeInTheDocument();
    expect(within(sum).getByText("₹1,180")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith(1000, "9848022338"));
  });
  it("a mobile that is not an Indian mobile stops before any order is made, with one plain sentence", () => {
    const create = vi.fn();
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm: vi.fn(), fail: vi.fn() }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.change(screen.getByLabelText("Mobile for the payment page (optional)"), { target: { value: "12345" } });
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    expect(screen.getByRole("alert")).toHaveTextContent("That mobile number does not look right. Use a 10-digit Indian mobile, or leave it empty.");
    expect(create).not.toHaveBeenCalled();
  });
  it("Cashfree's popup closes with an error but the order is paid: the server's check wins and the page says it was added", async () => {
    payOrder.mockResolvedValueOnce({ ok: false, reason: "failed" });
    const create = vi.fn(async () => ({ ok: true as const, order: { ...ORDER, provider: "cashfree" as const, paymentSessionId: "session_x" } }));
    const confirm = vi.fn(async () => ({ ok: true as const, addedText: "₹1,000" }));
    const fail = vi.fn();
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm, fail }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    expect(await screen.findByText("Done. ₹1,000 added to your balance.")).toBeInTheDocument();
    expect(fail).not.toHaveBeenCalled();
  });
  it("Cashfree's popup closes and the server sees no payment: the order is reported failed, nothing is claimed about money, and 'Check the payment' is there while paying again stays possible", async () => {
    payOrder.mockResolvedValueOnce({ ok: false, reason: "closed" });
    const create = vi.fn(async () => ({ ok: true as const, order: { ...ORDER, provider: "cashfree" as const, paymentSessionId: "session_x" } }));
    const confirm = vi.fn(async () => ({ ok: false as const, error: "not_verified" as const }));
    const fail = vi.fn();
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm, fail }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    await waitFor(() => expect(fail).toHaveBeenCalledWith("order_1", "dismissed"));
    expect(await screen.findByRole("alert")).toHaveTextContent("we see no payment yet. If money left your account, press Check the payment");
    expect(screen.queryByText(/added to your balance|Nothing was charged/)).toBeNull();
    expect(screen.getByRole("button", { name: "Check the payment" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Pay ₹1,180" })).toBeEnabled();
  });
  it("the window says paid but the server does not see it yet: never 'failed', no second payment, and 'Check the payment' asks again with the same order until it does", async () => {
    payOrder.mockResolvedValueOnce({ ok: true, paymentId: "pay_1", signature: "sig_1" });
    const create = vi.fn(async () => ({ ok: true as const, order: ORDER }));
    const confirm = vi.fn().mockResolvedValueOnce({ ok: false, error: "not_verified" }).mockResolvedValueOnce({ ok: false, error: "not_verified" }).mockResolvedValue({ ok: true, addedText: "₹1,000" });
    const fail = vi.fn();
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm, fail }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We have not seen your payment yet. Do not pay again.");
    expect(screen.getByRole("button", { name: "Pay ₹1,180" })).toBeDisabled();
    // choosing another amount, or closing and opening the sheet, does not lose it
    fireEvent.click(screen.getByRole("radio", { name: "₹2,000" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Do not pay again.");
    fireEvent.click(screen.getAllByRole("button", { name: "Close" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    expect(screen.getByRole("button", { name: /^Pay / })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Check the payment" }));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.getByRole("button", { name: "Check the payment" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Check the payment" }));
    expect(await screen.findByText("Done. ₹1,000 added to your balance.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Check the payment" })).toBeNull();
    expect(confirm.mock.calls).toEqual([["order_1", "pay_1", "sig_1"], ["order_1", "pay_1", "sig_1"], ["order_1", "pay_1", "sig_1"]]);
    expect(create).toHaveBeenCalledTimes(1);
    expect(fail).not.toHaveBeenCalled();
  });
  it.each([
    ["the server cannot be asked", async () => ({ ok: false as const, error: "unavailable" as const }), "We could not check the payment just now."],
    ["the server cannot ask the provider (503 payment_check_unavailable)", async () => ({ ok: false as const, error: "unchecked" as const }), "We could not check the payment just now."],
    ["the connection drops", async () => { throw new Error("net"); }, "We could not check the payment just now."],
    ["the two-step code is needed", async () => ({ ok: false as const, error: "mfa" as const }), "needs your two-step code"],
  ])("when %s after Cashfree's popup closed with an error, it is not known whether money went: not reported failed, no second payment", async (_n, confirm, said) => {
    payOrder.mockResolvedValueOnce({ ok: false, reason: "failed" });
    const create = vi.fn(async () => ({ ok: true as const, order: { ...ORDER, provider: "cashfree" as const, paymentSessionId: "session_x" } }));
    const fail = vi.fn();
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm: vi.fn(confirm), fail }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(said);
    expect(fail).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Pay ₹1,180" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Check the payment" })).toBeEnabled();
  });
  it("an amount the server refuses is one plain sentence and nothing is paid", async () => {
    const create = vi.fn(async () => ({ ok: false as const, error: "forbidden" as const }));
    const confirm = vi.fn();
    render(<AddCredits options={OPTIONS} words={words} actions={{ create, confirm, fail: vi.fn() }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.click(screen.getByRole("button", { name: "Pay ₹1,180" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the Owner can add credits.");
    expect(confirm).not.toHaveBeenCalled();
  });
  it("an amount outside the range keeps Pay off", () => {
    render(<AddCredits options={OPTIONS} words={words} actions={{ create: vi.fn(), confirm: vi.fn(), fail: vi.fn() }} />);
    fireEvent.click(screen.getByRole("button", { name: "Add credits" }));
    fireEvent.change(screen.getByLabelText(/Another amount/), { target: { value: "50" } });
    expect(screen.getByRole("button", { name: /^Pay/ })).toBeDisabled();
  });
});

describe("low balance and statement", () => {
  it("the low-balance line is the neutral notice with the button beside it", () => {
    render(<LowBalance minutes={4} words={words} add={<button type="button">Add credits</button>} />);
    expect(screen.getByRole("status")).toHaveTextContent("Your balance is low: about 4 minutes of calls left.");
    expect(screen.getByRole("button", { name: "Add credits" })).toBeInTheDocument();
  });
  const FIRST: StatementData = { items: [{ at: "2026-11-24T10:00:00Z", kind: "credit", label: "Top-up", amountPaise: 100000, amountText: "₹1,000", balanceAfterText: "₹1,100", invoiceNumber: "S19-2627-000001" }, { at: "2026-11-24T11:00:00Z", kind: "usage", label: "Calls", amountPaise: -500, amountText: "-₹5", balanceAfterText: "₹1,095", invoiceNumber: null }], hasMore: true, nextBefore: "b1", balanceText: "₹1,095", openingText: null, closingText: null };
  it("lists what was added and taken, links a top-up to its invoice and reads earlier lines on request", async () => {
    const load = vi.fn(async () => ({ ok: true as const, statement: { ...FIRST, items: [{ ...FIRST.items[1], label: "Earlier" }], hasMore: false, nextBefore: null } }));
    render(<Statement first={FIRST} words={words} base="/b" load={load} />);
    expect(screen.getByRole("link", { name: "Invoice S19-2627-000001" })).toHaveAttribute("href", "/b/billing/invoices/S19-2627-000001");
    expect(screen.getByText("+ ₹1,000")).toBeInTheDocument();
    expect(screen.getByText("− ₹5")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show earlier" }));
    expect(await screen.findByText("Earlier")).toBeInTheDocument();
    expect(load).toHaveBeenCalledWith("b1");
    expect(screen.queryByRole("button", { name: "Show earlier" })).toBeNull();
  });
});
