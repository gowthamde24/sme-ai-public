import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseStatement, parseTopups, type Topup, type TopupOptions } from "@/lib/api/credits";
import { parseUsageByEmployee } from "@/lib/api/usage-by-employee";
import type { BillingBalance } from "@/lib/billing-v6/balance";

import { CreditsPage, billingTabHref, type BillingTab } from "./CreditsPage";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("cr.") || k.startsWith("emp.role.") || k === "emp.status.archived"));
const BASE = "/app/tenants/t1";
const BAL: BillingBalance = { paise: 482500, text: "₹4,825", minutesEstimate: 96, planId: null, planName: null, low: false, topupAvailable: true, freeStartGranted: false, freeStartLeftText: null, includedMinutes: null, includedMinutesLeft: null, subscription: null };
const OPTIONS: TopupOptions = { gstPercent: 18, customMin: 100, customMax: 100000, mode: "fake", checkoutReady: true, presets: [{ addedPaise: 100000, gstPaise: 18000, totalPaise: 118000, addedText: "₹1,000", gstText: "", totalText: "" }] };
const TOPUPS = parseTopups({ items: [{ order_id: "o1", state: "paid", added_text: "₹1,000", total_text: "₹1,180", created_at: "2026-11-24T10:00:00Z", paid_at: "2026-11-24T10:01:00Z", invoice_number: "S19-2627-000001", refunded: false }] });
const STATEMENT = parseStatement({ items: [{ at: "2026-11-24T10:01:00Z", kind: "credit", label: "Top-up", amount_paise: 100000, amount_text: "₹1,000", balance_after_text: "₹1,250", invoice_number: "S19-2627-000001" }], has_more: false, balance_text: "₹1,250" });
const E1 = "22222222-2222-4222-8222-222222222222";
const E2 = "33333333-3333-4333-8333-333333333333";
const ROW = { employee_id: E1, name: "Priya", role: "sales", is_default: true, status: "on", spent_paise: 550, spent_text: "₹5.50", calls: 3, minutes: 4.5, avg_paise_per_call: 183, avg_per_call_text: "₹1.83", avg_call_seconds: 80, share: 0.9167 };
const USAGE = {
  days: 30, total_spent_paise: 600, total_spent_text: "₹6", employees: [ROW, { ...ROW, employee_id: E2, name: "Ravi", role: "follow_up", is_default: false, spent_paise: 0, spent_text: "₹0", calls: 0, minutes: 0, avg_paise_per_call: null, avg_per_call_text: null, avg_call_seconds: null, share: null }],
  searches: { spent_paise: 50, spent_text: "₹0.50", searches: 1, share: 0.0833 }, balance_paise: 99400, balance_text: "₹994", daily_spend_paise: 43, runway_days: 2319, runway_text: "about 2319 days", spent_24h_paise: 300, spent_24h_text: "₹3", calls_30d: 3, last_top_up: { at: "2026-11-27T10:58:16Z", amount_paise: 100000, amount_text: "₹1,000" },
};
const actions = { create: vi.fn(), confirm: vi.fn(), fail: vi.fn(), statement: vi.fn() };
type Over = Partial<React.ComponentProps<typeof CreditsPage>>;
const page = (tab: BillingTab, over: Over = {}) =>
  render(<CreditsPage words={words} lang="en" base={BASE} tab={tab} help={null} balance={BAL} options={OPTIONS} topups={TOPUPS as readonly Topup[]} statement={STATEMENT} owner actions={actions} usage={parseUsageByEmployee(USAGE)} usageDays={30} {...over} />);
const part = (p: string) => document.querySelector(`[data-part="${p}"]`) as HTMLElement;

describe("the free start line under the Balance card (16 Dec 2026)", () => {
  it("only while free credit is left: the API's own amount text, used before the credits you add; nothing on the other tabs", () => {
    page("overview", { planBalance: { ...BAL, freeStartGranted: true, freeStartLeftText: "₹30" } });
    expect(part("free-start-left")).toHaveTextContent("Free start: ₹30 of your free credit is left. It is used before the credits you add.");
    cleanup();
    page("overview", { planBalance: { ...BAL, freeStartGranted: true, freeStartLeftText: null } });
    expect(part("free-start-left")).toBeNull();
    cleanup();
    page("overview", { balance: { ...BAL, freeStartLeftText: "₹12.50" } }); // no plan balance read: the page's own balance
    expect(part("free-start-left")).toHaveTextContent("Free start: ₹12.50 of your free credit is left.");
    cleanup();
    page("statement", { planBalance: { ...BAL, freeStartLeftText: "₹30" } });
    expect(part("free-start-left")).toBeNull();
  });
});

describe("Billing as tabs", () => {
  it("three real links, Overview the page itself, the open one marked", () => {
    page("statement");
    const nav = screen.getByRole("navigation", { name: "Billing sections" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((a) => a.textContent)).toEqual(["Overview", "Statement", "Billing details"]);
    expect(links.map((a) => a.getAttribute("href"))).toEqual([BASE + "/billing", BASE + "/billing?tab=statement", BASE + "/billing?tab=details"]);
    expect(links[1]).toHaveAttribute("aria-current", "page");
    expect(billingTabHref(BASE, "details")).toBe(`${BASE}/billing?tab=details`);
  });
  it("Overview: the balance with how long it lasts, spent in 24 hours, calls in 30 days, the last top-up with its date, and Add credits", () => {
    page("overview");
    expect(part("balance")).toHaveTextContent("₹4,825");
    expect(part("runway")).toHaveTextContent("about 2,319 days at this pace");
    expect(part("spent-24h")).toHaveTextContent("Spent in 24 hours₹3");
    expect(part("calls-30d")).toHaveTextContent("Calls in 30 days3");
    expect(part("last-topup")).toHaveTextContent("₹1,000");
    expect(part("last-topup")).toHaveTextContent("27 Nov 2026");
    expect(screen.getByRole("button", { name: "Add credits" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="statement"]')).toBeNull(); // the statement is the next tab
  });
  it("no runway number when nothing was spent: it says so", () => {
    page("overview", { usage: parseUsageByEmployee({ ...USAGE, runway_days: null, runway_text: null, daily_spend_paise: null }) });
    expect(part("runway")).toHaveTextContent("No spending yet");
    expect(part("runway")).not.toHaveTextContent(/\d+ days/);
  });
  it("without the usage route the overview keeps the balance and the last top-up, says the spending is not available, and draws no numbers", () => {
    page("overview", { usage: null });
    expect(part("balance")).toHaveTextContent("₹4,825");
    expect(part("last-topup")).toHaveTextContent("₹1,000");
    expect(part("usage-na")).toHaveTextContent("not available yet");
    expect(document.querySelector('[data-part="spent-24h"]')).toBeNull();
    expect(part("spend")).toHaveTextContent("not available yet");
  });
  it("spending by employee: a row each with calls, minutes, spent, average and share, a Searches row, the total, and 7 / 30 / 90 as links", () => {
    page("overview");
    const rows = [...part("spend-table").querySelectorAll("tbody tr")].map((r) => [...r.children].map((c) => c.textContent));
    expect(rows[0]).toEqual(["Priya4.5 minutes", "Sales helper", "3", "4.5", "₹5.50", "₹1.83", "92%"]);
    expect(rows[1]).toEqual(["Ravi", "Follow-up helper", "0", "-", "₹0", "-", "-"]);
    expect(rows[2]).toEqual(["Lead Finder searches", "-", "1", "-", "₹0.50", "-", "8%"]);
    expect(part("spend-table").querySelector("tfoot")).toHaveTextContent("Total4.5 minutes34.5₹6");
    const days = within(part("spend-days")).getAllByRole("link");
    expect(days.map((a) => a.getAttribute("href"))).toEqual([`${BASE}/billing?days=7#usage`, `${BASE}/billing#usage`, `${BASE}/billing?days=90#usage`]);
    expect(days[1]).toHaveAttribute("aria-current", "page");
  });
  it("nothing spent in the period: one plain line and no table", () => {
    page("overview", { usageDays: 7, usage: parseUsageByEmployee({ ...USAGE, days: 7, total_spent_paise: 0, total_spent_text: "₹0", employees: [{ ...ROW, spent_paise: 0, spent_text: "₹0", calls: 0, minutes: 0, avg_paise_per_call: null, avg_per_call_text: null, share: null }], searches: { spent_paise: 0, spent_text: "₹0", searches: 0, share: null } }) });
    expect(part("spend-none")).toHaveTextContent("Nothing spent in the last 7 days.");
    expect(document.querySelector('[data-part="spend-table"]')).toBeNull();
  });
  it("What calls cost says our five rules in plain words", () => {
    page("overview");
    expect([...part("call-costs").querySelectorAll("li")].map((li) => li.textContent)).toEqual(["5 credits a minute", "Nobody picks up: it costs nothing", "Calls are billed in 30-second blocks", "Calls you receive cost the same as calls we make", "Testing is free"]);
  });
  it("the debt and low-balance lines stay on Overview", () => {
    page("overview", { debtPaise: 3500, balance: { ...BAL, low: true } });
    expect(part("debt")).toHaveTextContent("below zero");
    cleanup();
    page("overview", { balance: { ...BAL, low: true } });
    expect(part("low-balance")).toBeInTheDocument();
  });
  it("Statement: today's statement and the invoices list", () => {
    page("statement");
    expect(part("statement")).toHaveTextContent("Top-up");
    expect(within(part("invoices")).getByRole("link", { name: "Invoice S19-2627-000001" })).toHaveAttribute("href", `${BASE}/billing/invoices/S19-2627-000001`);
    expect(document.querySelector('[data-part="balance"]')).toBeNull();
    expect(document.querySelector('[data-part="spend"]')).toBeNull();
  });
  it("Billing details: name, address, PIN and GSTIN read only, with the way to Settings; what is not set says so", () => {
    page("details", { workspace: { name: "Sri Lakshmi Textiles", type: "textiles", typeName: null, typeLabel: null, city: "Hyderabad", phone: null, addressLine: "12 Main Road", area: "Begum Bazaar", pincode: "500012", mapsUrl: null, languages: ["te"], logoUrl: null, nameUsedIn: [] }, business: { gstin: "36ABCDE1234F1Z5", state: "Telangana" } });
    const d = part("billing-details");
    expect(d).toHaveTextContent("Business nameSri Lakshmi Textiles");
    expect(d).toHaveTextContent("Address12 Main Road, Begum Bazaar, Hyderabad");
    expect(d).toHaveTextContent("PIN code500012");
    expect(d).toHaveTextContent("GSTIN36ABCDE1234F1Z5 (Telangana)");
    expect(within(d).getByRole("link", { name: "Open billing details" })).toHaveAttribute("href", `${BASE}/settings?section=business`);
    expect(d.querySelector("input, button")).toBeNull();
    cleanup();
    page("details", { workspace: { name: "Shop", type: "other", typeName: null, typeLabel: null, city: null, phone: null, addressLine: null, area: null, pincode: null, mapsUrl: null, languages: [], logoUrl: null, nameUsedIn: [] }, business: { gstin: null, state: null } });
    expect(part("billing-details")).toHaveTextContent("AddressNot set");
    expect(part("billing-details")).toHaveTextContent("GSTINNot set");
    cleanup();
    page("details", { workspace: null, business: null });
    expect(part("billing-details")).toHaveTextContent("We could not do that just now");
  });
});

describe("no payment provider ready (C1, 14 Dec 2026: every payment start would answer 503)", () => {
  it("the Owner sees one calm sentence and no payment button; with a ready provider, Add credits as before", () => {
    page("overview", { options: { ...OPTIONS, mode: "live", checkoutReady: false } });
    expect(part("payments-soon")).toHaveTextContent("Payments open soon");
    expect(screen.queryByRole("button", { name: /add credits|add money|pay/i })).toBeNull();
    cleanup();
    page("overview");
    expect(document.querySelector('[data-part="payments-soon"]')).toBeNull();
  });
});

