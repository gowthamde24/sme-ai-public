import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseInvoice } from "@/lib/api/credits";

vi.mock("next/link", () => ({ default: ({ href, children, ...r }: { href: string; children: React.ReactNode }) => <a href={href} {...r}>{children}</a> }));

import { InvoiceView } from "./InvoiceView";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("cr.")));
const WIRE = { number: "S19-2627-000007", kind: "topup", issued_at: "2026-11-24T10:01:00Z", description: "Stack19 credits", subtotal_text: "₹500", gst_text: "₹90", total_text: "₹590", total_paise: 59000, gst_percent: 18, tax_split: "cgst_sgst", cgst_text: "₹45", sgst_text: "₹45", buyer_name: "Neelambari Silks", buyer_gstin: "36ABCDE1234F1Z5", buyer_address: "12-4-56 Gandhi Road, Dharmavaram", buyer_state: "Telangana", buyer_state_code: "36", seller_name: "Example Seller (Test)", seller_gstin: "00AAAAA0000A0Z0", seller_address: "1 Example Street, Test City", seller_sac: "000000", seller_pan: "AAAAA0000A", seller_email: "billing@example.com", seller_details_missing: false, payment_method: "UPI", payment_reference: "cf_order_9.1000000000000000001", paid_at: "2026-11-24T10:01:30Z", status: "paid" };
const draw = (over: Record<string, unknown> = {}) => render(<InvoiceView invoice={parseInvoice({ ...WIRE, ...over })} words={words} back="/b/billing" />);
afterEach(cleanup);

describe("the tax invoice", () => {
  it("is an A4 sheet with the logo, the seller, the title, the number, the date, Paid and the big amount line", () => {
    draw();
    const sheet = document.querySelector('[data-part="invoice-sheet"]') as HTMLElement;
    expect(within(sheet).getByRole("heading", { level: 1 })).toHaveTextContent("Tax invoice");
    expect(sheet.querySelector('[data-part="invoice-logo"]')).toHaveTextContent("Stack19");
    expect(sheet).toHaveTextContent("Example Seller (Test)");
    expect(sheet).toHaveTextContent("GSTIN: 00AAAAA0000A0Z0");
    expect(sheet).toHaveTextContent("PAN: AAAAA0000A");
    expect(sheet.querySelector('[data-part="invoice-status"]')).toHaveTextContent("Paid");
    expect(sheet.querySelector('[data-part="invoice-summary"]')).toHaveTextContent("Paid ₹590");
    expect(sheet).toHaveTextContent("S19-2627-000007");
    expect(sheet).toHaveTextContent("24 Nov 2026");
  });
  it("has the Bill-to and Place-of-supply boxes, the items table with SAC, CGST and SGST, the totals, the amount in words and the payment box", () => {
    draw();
    expect(document.querySelector('[data-part="invoice-billto"]')).toHaveTextContent("Neelambari Silks");
    expect(document.querySelector('[data-part="invoice-billto"]')).toHaveTextContent("GSTIN: 36ABCDE1234F1Z5");
    expect(document.querySelector('[data-part="invoice-supply"]')).toHaveTextContent("Telangana (36)");
    const table = document.querySelector('[data-part="invoice-items"]') as HTMLElement;
    expect(within(table).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(["Description", "SAC", "Qty", "Rate", "Taxable value", "CGST 9% + SGST 9%", "Amount"]);
    expect(table).toHaveTextContent("000000");
    expect(document.querySelector('[data-part="invoice-totals"]')).toHaveTextContent("CGST 9%₹45");
    expect(document.querySelector('[data-part="invoice-words"]')).toHaveTextContent("Rupees Five Hundred Ninety only");
    expect(document.querySelector('[data-part="invoice-ref"]')).toHaveTextContent("Cashfree · 1000000000000000001");
    expect(document.querySelector('[data-part="invoice-ref"]')).toHaveAttribute("title", "cf_order_9.1000000000000000001");
    expect(document.querySelector('[data-part="invoice-footer"]')).toHaveTextContent("This is a computer-generated invoice and needs no signature.");
    expect(document.querySelector('[data-part="invoice-footer"]')).toHaveTextContent("support@stack19.com");
  });
  it("says whether tax is payable on reverse charge only when the API says; a method that already names the provider leaves the reference as the id", () => {
    draw();
    expect(document.querySelector('[data-part="invoice-reverse-charge"]')).toBeNull();
    cleanup();
    draw({ reverse_charge: false, payment_method: "Cashfree" });
    expect(document.querySelector('[data-part="invoice-reverse-charge"]')).toHaveTextContent("Tax payable on reverse charge: No");
    expect(document.querySelector('[data-part="invoice-ref"]')?.textContent).toBe("1000000000000000001");
    cleanup();
    draw({ reverse_charge: true });
    expect(document.querySelector('[data-part="invoice-reverse-charge"]')).toHaveTextContent("Tax payable on reverse charge: Yes");
  });
  it("another state pays IGST, and a seller with no GSTIN is a Bill of supply", () => {
    draw({ tax_split: "igst", igst_text: "₹90", seller_gstin: "", cgst_text: "", sgst_text: "" });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Bill of supply");
    expect(within(document.querySelector('[data-part="invoice-items"]') as HTMLElement).getAllByRole("columnheader")[5]).toHaveTextContent("IGST 18%");
  });
  it("the Draft note is only there while the seller's details are missing, and a credit note says so", () => {
    draw();
    expect(screen.queryByRole("note")).toBeNull();
    cleanup();
    draw({ seller_details_missing: true, kind: "credit_note", against_number: "S19-2627-000001" });
    expect(screen.getByRole("note")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Credit note");
    expect(document.querySelector('[data-part="invoice-sheet"]')).toHaveTextContent("Against S19-2627-000001");
    expect(document.querySelector('[data-part="invoice-status"]')).toBeNull();
  });
  it("the toolbar (back and print) is outside the sheet and is hidden when printing", () => {
    draw();
    const bar = document.querySelector('[data-part="invoice-toolbar"]') as HTMLElement;
    expect(bar.className).toContain("print:hidden");
    expect(within(bar).getByRole("link", { name: /Back|billing/i })).toHaveAttribute("href", "/b/billing");
    expect(within(bar).getByRole("button")).toBeInTheDocument();
    expect(bar.closest('[data-part="invoice-sheet"]')).toBeNull();
  });
  it("hides the Place-of-supply box while the buyer's state is unknown, and the SAC column while there is no SAC", () => {
    draw({ place_of_supply: null, buyer_state: "", buyer_state_code: "", seller_sac: "" });
    expect(document.querySelector('[data-part="invoice-supply"]')).toBeNull();
    expect(within(document.querySelector('[data-part="invoice-items"]') as HTMLElement).queryByRole("columnheader", { name: "SAC" })).toBeNull();
  });
});
