import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const debit = vi.fn();
const resend = vi.fn();
vi.mock("@/app/staff/money-actions", () => ({ debitAction: (...a: unknown[]) => debit(...a), resendAction: (...a: unknown[]) => resend(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

import { MoneyDialog } from "@/components/v2/app/staff/money-dialog";

const T = "e00d4db1-2c99-46a9-a273-07b9b9ff764c";
afterEach(() => {
  cleanup();
  debit.mockReset();
  resend.mockReset();
});

describe("Take back credits", () => {
  it("checks the two amounts here and asks for no code (owner 14 Dec 2026): a stray second_confirm_required says to sign in again, then the same amounts go through", async () => {
    debit.mockResolvedValueOnce({ ok: false, failure: "second_confirm_required" }).mockResolvedValueOnce({ ok: true, text: "Took back ₹50. The balance is now ₹10." });
    render(<MoneyDialog kind="debit" tenantId={T} name="Demo" onClose={() => undefined} />);
    fireEvent.change(screen.getByLabelText("Amount in ₹"), { target: { value: "50" } });
    fireEvent.change(screen.getByLabelText("Type the amount again"), { target: { value: "60" } });
    fireEvent.click(screen.getByLabelText("A support ticket"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "Charged a test call by mistake" } });
    fireEvent.click(screen.getByRole("button", { name: "Take back" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("the same twice");
    expect(debit).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Type the amount again"), { target: { value: "50" } });
    fireEvent.click(screen.getByRole("button", { name: "Take back" }));
    await waitFor(() => expect(debit).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Sign in to the console again, then try once more."));
    expect(screen.queryByLabelText(/6-digit code/)).toBeNull();
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/authenticator/i);
    await waitFor(() => expect(screen.getByRole("button", { name: "Take back" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Take back" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Took back ₹50"));
    expect(debit).toHaveBeenCalledTimes(2);
    const keyless = (call: unknown[]) => ({ ...(call[1] as Record<string, unknown>), key: null });
    expect(keyless(debit.mock.calls[1]!)).toEqual(keyless(debit.mock.calls[0]!)); // a clear refusal starts a new key; everything else is the same
    expect(debit.mock.calls[0]![1]).toMatchObject({ amountPaise: 5000, confirmPaise: 5000 });
  });
});

describe("Resend an invoice", () => {
  it("needs a reason in words and says where it went", async () => {
    resend.mockResolvedValue({ ok: true, text: "Sent to s***@example.test." });
    render(<MoneyDialog kind="resend" tenantId={T} number="S19-2627-000101" name="Demo" onClose={() => undefined} />);
    fireEvent.click(screen.getByLabelText("The business asked me to look"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "Owner lost the e-mail" } });
    fireEvent.click(screen.getByRole("button", { name: "Resend" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Sent to s***@example.test."));
    expect(resend).toHaveBeenCalledWith(T, "S19-2627-000101", "customer_asked", "Owner lost the e-mail");
  });
});

describe("the server checks", () => {
  it("refuse a bad amount, a mismatch, a bad key or no words before anything is sent", async () => {
    vi.resetModules();
    vi.doUnmock("@/app/staff/money-actions");
    vi.doMock("@/lib/staff/load", () => ({ staffSource: async () => ({ mock: true, role: "owner" }) }));
    const { debitAction, resendAction } = await import("@/app/staff/money-actions");
    const good = { amountPaise: 5000, confirmPaise: 5000, code: "support_ticket", text: "A real reason", key: "abcdefgh12" };
    expect(await debitAction(T, good)).toMatchObject({ ok: true });
    expect(await debitAction(T, { ...good, confirmPaise: 6000 })).toEqual({ ok: false, failure: "invalid" });
    expect(await debitAction(T, { ...good, amountPaise: 400_000, confirmPaise: 400_000 })).toEqual({ ok: false, failure: "invalid" });
    expect(await debitAction(T, { ...good, key: "x" })).toEqual({ ok: false, failure: "invalid" });
    expect(await debitAction(T, { ...good, text: "" })).toEqual({ ok: false, failure: "reason_required" });
    expect(await resendAction(T, "NOT-A-NUMBER", "support_ticket", "words")).toEqual({ ok: false, failure: "invalid" });
  });
});
