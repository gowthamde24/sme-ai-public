import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refund = vi.fn();
vi.mock("@/app/staff/money-actions", () => ({ refundAction: (...a: unknown[]) => refund(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

import { RefundDialog } from "@/components/v2/app/staff/refund-dialog";
import { ApiContractError, ApiRequestError } from "@/lib/api/client";

import { failureOf } from "./source";
import { canRefund, parseRefund, parseTopups, sampleTopupsJson } from "./topups";

const T = "e00d4db1-2c99-46a9-a273-07b9b9ff764c";
afterEach(() => {
  cleanup();
  refund.mockReset();
});

const open = () => {
  render(<RefundDialog tenantId={T} orderId="cf_sample_118" amountText="₹118" invoice="S19-2627-000118" name="Stack19 practice" onClose={() => undefined} />);
  fireEvent.click(screen.getByLabelText("Duplicate payment"));
  fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "Owner's practice top-up, refund test" } });
};
const press = () => fireEvent.click(screen.getByRole("button", { name: "Refund ₹118" }));

describe("the top-ups list (C1's admin-topups-refund.md)", () => {
  it("reads the rows; the Refund button only for a paid top-up with something to send back and no refund at the bank", () => {
    const rows = parseTopups(sampleTopupsJson(new Date("2026-12-16T10:00:00Z")));
    expect(rows.map((r) => [r.totalText, r.refundStatus, canRefund(r)])).toEqual([["₹118", null, true], ["₹590", "pending", false], ["₹1,180", "done", false]]);
    expect(canRefund({ ...rows[0]!, refundStatus: "failed" })).toBe(true); // a failed refund may be tried again
    expect(canRefund({ ...rows[0]!, state: "pending" })).toBe(false);
    expect(canRefund({ ...rows[0]!, refundablePaise: 0 })).toBe(false);
  });
  it("refuses a wrong shape", () => {
    const ok = sampleTopupsJson() as { items: Record<string, unknown>[] };
    expect(() => parseTopups({ items: [{ ...ok.items[0], state: "lost" }] })).toThrow(ApiContractError);
    expect(() => parseTopups({ items: [{ ...ok.items[0], order_id: "a b" }] })).toThrow(ApiContractError);
    expect(() => parseTopups({ items: [{ ...ok.items[0], refundable_paise: -1 }] })).toThrow(ApiContractError);
    expect(() => parseRefund({ status: "maybe", refund_text: "₹1" })).toThrow(ApiContractError);
  });
  it("maps the refund refusals to their own words", () => {
    expect(failureOf(new ApiRequestError(502, "refund_declined", "x"))).toBe("refund_declined");
    expect(failureOf(new ApiRequestError(502, "refund_unconfirmed", "x"))).toBe("refund_unconfirmed");
    expect(failureOf(new ApiRequestError(409, "refund_nothing_unused", "x"))).toBe("refund_nothing_unused");
    expect(failureOf(new ApiRequestError(409, "refund_already_done", "x"))).toBe("refund_already_done");
    expect(failureOf(new ApiRequestError(404, "refund_not_a_topup", "x"))).toBe("refund_not_a_topup");
    expect(failureOf(new ApiRequestError(404, "not_found", "x"))).toBe("not_found");
    expect(failureOf(new ApiRequestError(502, "bad_gateway", "x"))).toBe("unavailable");
  });
});

describe("the Refund dialog", () => {
  it("shows the amount before the press and says 'Refunded' with the credit note when Cashfree says done", async () => {
    refund.mockResolvedValue({ ok: true, status: "done", text: "Refunded ₹118. Credit note C19-2627-000001." });
    open();
    expect(screen.getByRole("dialog")).toHaveTextContent("Sends ₹118 back to the customer through Cashfree for invoice S19-2627-000118");
    press();
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Refunded ₹118. Credit note C19-2627-000001."));
    expect(refund).toHaveBeenCalledWith(T, "cf_sample_118", expect.objectContaining({ code: "billing_dispute", text: "Duplicate payment: Owner's practice top-up, refund test" }));
    expect((refund.mock.calls[0]![2] as { key: string }).key).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  });
  it("pending = with the bank, no credit note yet", async () => {
    refund.mockResolvedValue({ ok: true, status: "pending", text: "The refund of ₹118 is with the bank. The credit note is made when it is done; open this page again later to see it." });
    open();
    press();
    await waitFor(() => expect(screen.getByRole("status")).toHaveAttribute("data-refund", "pending"));
    expect(screen.getByRole("status")).toHaveTextContent("with the bank");
  });
  it("declined = nothing changed, may try again with a NEW key", async () => {
    refund.mockResolvedValueOnce({ ok: false, failure: "refund_declined" }).mockResolvedValueOnce({ ok: true, status: "done", text: "Refunded ₹118." });
    open();
    press();
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("The refund was not made. Nothing changed."));
    await waitFor(() => expect(screen.getByRole("button", { name: "Refund ₹118" })).toBeEnabled());
    press();
    await waitFor(() => expect(refund).toHaveBeenCalledTimes(2));
    expect((refund.mock.calls[1]![2] as { key: string }).key).not.toBe((refund.mock.calls[0]![2] as { key: string }).key);
  });
  it("a lost answer keeps the SAME key, so pressing again is the same refund", async () => {
    refund.mockResolvedValueOnce({ ok: false, failure: "unavailable" }).mockResolvedValueOnce({ ok: true, status: "done", text: "Refunded ₹118." });
    open();
    press();
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("button", { name: "Refund ₹118" })).toBeEnabled());
    press();
    await waitFor(() => expect(refund).toHaveBeenCalledTimes(2));
    expect((refund.mock.calls[1]![2] as { key: string }).key).toBe((refund.mock.calls[0]![2] as { key: string }).key);
  });
  it("unconfirmed = do NOT try again: the Refund button is gone and the words say to check Cashfree first", async () => {
    refund.mockResolvedValue({ ok: false, failure: "refund_unconfirmed" });
    open();
    press();
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Do NOT try again. Check this payment in the Cashfree dashboard first"));
    expect(screen.queryByRole("button", { name: "Refund ₹118" })).toBeNull();
    expect(screen.getByRole("button", { name: "Close" })).toBeInTheDocument();
    expect(refund).toHaveBeenCalledTimes(1);
  });
  it("offers only the owner's refund reasons (16 Dec 2026), each sent as its API code with its words first", async () => {
    refund.mockResolvedValue({ ok: true, status: "done", text: "Refunded ₹118." });
    render(<RefundDialog tenantId={T} orderId="cf_sample_118" amountText="₹118" invoice={null} name="Demo" onClose={() => undefined} />);
    expect(screen.getAllByRole("radio").map((r) => (r.parentElement as HTMLElement).textContent)).toEqual(["Duplicate payment", "Credits not added", "Wrong charge by us", "Other mistake of ours"]);
    fireEvent.click(screen.getByRole("button", { name: "Refund ₹118" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose what went wrong");
    expect(refund).not.toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText("Other mistake of ours"));
    fireEvent.change(screen.getByLabelText(/Say what happened/), { target: { value: "Test call charged twice by our bug" } });
    fireEvent.click(screen.getByRole("button", { name: "Refund ₹118" }));
    await waitFor(() => expect(refund).toHaveBeenCalledWith(T, "cf_sample_118", expect.objectContaining({ code: "other", text: "Other mistake of ours: Test call charged twice by our bug" })));
  });
  it("asks for no authenticator code", () => {
    open();
    expect(screen.queryByLabelText(/6-digit code/)).toBeNull();
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/authenticator/i);
  });
});
