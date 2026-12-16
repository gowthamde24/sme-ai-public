// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ note: vi.fn(), check: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: h.refresh, push: vi.fn(), replace: vi.fn() }) }));
vi.mock("@/app/staff/actions", () => ({ creditNoteAction: h.note, paymentsCheckAction: h.check, staffSignOutAction: vi.fn() }));
// the credit-note box is its own chunk in the page (credit-note-box.tsx); here it is there at once
vi.mock("next/dynamic", async () => { const m = await import("./credit-note-box"); return { default: () => m.Box }; });

import { parseRegister } from "@/lib/staff/invoices";
import { registerJson } from "@/lib/staff/invoice-fixtures";
import { readPeriod } from "@/lib/staff/invoice-periods";

import { InvoiceRegister, type RegisterFilters } from "./Invoices";

const NOW = new Date("2026-11-30T12:00:00Z");
const filters = (over: Record<string, string> = {}): RegisterFilters => ({ period: readPeriod(over, NOW), kind: null, q: "", cursor: null, keepRole: null });
const register = parseRegister(registerJson({ from: "2026-11-01", to: "2026-11-30", kind: null, q: "" }));
const draw = (f = filters(), download: string | null = null) => render(<InvoiceRegister filters={f} register={register} download={download} />);
beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("the staff invoice register", () => {
  it("shows totals for invoices, credit notes and the net, and offers a note only where something can still be credited", () => {
    const { container } = draw();
    const row = (k: string) => container.querySelector(`[data-total="${k}"]`) as HTMLElement;
    expect(row("invoices")).toHaveTextContent("₹3,538.82");
    expect(row("creditNotes")).toHaveTextContent("₹590.00");
    expect(row("net")).toHaveTextContent("₹2,948.82");
    expect(screen.getAllByRole("button", { name: /^Credit note: / })).toHaveLength(2);
    expect(within(container.querySelector('[data-kind="credit_note"]') as HTMLElement).queryByRole("button")).toBeNull();
    expect(container.querySelector('[data-kind="credit_note"]')).toHaveTextContent("against S19-2627-000002");
  });
  it("is a plain GET form with only the chosen period's fields; the downloads carry the period and not the type or search", () => {
    const { container } = draw({ ...filters({ period: "quarter", fy: "2026", quarter: "3" }), kind: "topup", q: "silks" });
    const form = container.querySelector("form") as HTMLFormElement;
    expect([form.getAttribute("method"), form.getAttribute("action")]).toEqual(["get", "/staff/invoices"]);
    expect([...form.querySelectorAll("[name]")].map((e) => e.getAttribute("name"))).toEqual(["period", "fy", "quarter", "kind", "q"]);
    expect(container.querySelector('[data-part="zip"]')).toHaveAttribute("href", "/staff/invoices/download?file=zip&period=quarter&fy=2026&quarter=3");
  });
  it("says why a download did not work", () => {
    draw(filters(), "too_many");
    expect(screen.getByRole("alert")).toHaveTextContent("more than 200 documents");
  });
  it("a credit note: checked here, no code asked (owner 14 Dec 2026): a stray second_confirm_required says to sign in again, then the SAME note with the SAME key", async () => {
    h.note.mockResolvedValueOnce({ ok: false, failure: "second_confirm_required" }).mockResolvedValue({ ok: true, data: { number: "C19-2627-000002", totalPaise: 59000, gstPaise: 9000, againstNumber: "S19-2627-000002", replayed: false } });
    draw();
    fireEvent.click(screen.getByRole("button", { name: "Credit note: S19-2627-000002" }));
    const box = () => within(screen.getByRole("dialog"));
    const amount = () => box().getByLabelText("Amount in rupees, GST included");
    fireEvent.change(amount(), { target: { value: "590.01" } });
    fireEvent.click(box().getByRole("button", { name: "Raise credit note" }));
    expect(await box().findByRole("alert")).toHaveTextContent("more than can still be credited");
    fireEvent.change(amount(), { target: { value: "590" } });
    fireEvent.click(box().getByRole("button", { name: "Raise credit note" }));
    expect(await box().findByRole("alert")).toHaveTextContent("Choose a reason");
    expect(h.note).not.toHaveBeenCalled();
    fireEvent.click(box().getByLabelText("A billing question"));
    fireEvent.change(box().getByLabelText("What happened (3 to 300 characters)"), { target: { value: "Charged twice" } });
    fireEvent.click(box().getByRole("button", { name: "Raise credit note" }));
    await waitFor(() => expect(box().getByRole("alert")).toHaveTextContent("Sign in to the console again, then try once more."));
    expect(box().queryByLabelText("6-digit code")).toBeNull();
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/authenticator/i);
    await waitFor(() => expect(box().getByRole("button", { name: "Raise credit note" })).toBeEnabled());
    fireEvent.click(box().getByRole("button", { name: "Raise credit note" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Credit note C19-2627-000002 for ₹590.00 was raised against S19-2627-000002. It moves no money");
    expect(h.note).toHaveBeenCalledTimes(2);
    expect(h.note.mock.calls[0]).toEqual(h.note.mock.calls[1]);
    expect(h.note.mock.calls[0][2]).toMatchObject({ totalPaise: 59000, code: "billing_dispute", text: "Charged twice", key: expect.stringMatching(/^cn-[0-9a-f-]{36}$/) });
  });
  it("an unknown outcome keeps the same key for the next press; a new box has a new key", async () => {
    h.note.mockResolvedValue({ ok: false, failure: "unavailable" });
    draw();
    const open = () => {
      fireEvent.click(screen.getByRole("button", { name: "Credit note: S19-2627-000001" }));
      const box = within(screen.getByRole("dialog"));
      fireEvent.change(box.getByLabelText("Amount in rupees, GST included"), { target: { value: "10" } });
      fireEvent.click(box.getByLabelText("A support ticket"));
      fireEvent.change(box.getByLabelText("What happened (3 to 300 characters)"), { target: { value: "Ticket 12" } });
      return box;
    };
    let box = open();
    fireEvent.click(box.getByRole("button", { name: "Raise credit note" }));
    expect(await box.findByRole("alert")).toHaveTextContent("the same note is never raised twice");
    await waitFor(() => expect(box.getByRole("button", { name: "Raise credit note" })).toBeEnabled());
    fireEvent.click(box.getByRole("button", { name: "Raise credit note" }));
    await waitFor(() => expect(h.note).toHaveBeenCalledTimes(2));
    fireEvent.click(box.getByRole("button", { name: "Cancel" }));
    box = open();
    fireEvent.click(box.getByRole("button", { name: "Raise credit note" }));
    await waitFor(() => expect(h.note).toHaveBeenCalledTimes(3));
    const keys = h.note.mock.calls.map((c) => c[2].key);
    expect(keys[0]).toBe(keys[1]);
    expect(keys[2]).not.toBe(keys[0]);
  });
});
