import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";
import { LANGS } from "@/i18n/lang";
import { parseStatement, parseTopups, type Topup, type TopupOptions } from "@/lib/api/credits";
import { parseUsageByEmployee } from "@/lib/api/usage-by-employee";
import { parseBalance } from "@/lib/balance/source";
import { parseRentDue } from "@/lib/billing/rent-due";
import { parseBillingBalance, type BillingBalance } from "@/lib/billing-v6/balance";

import { CreditsPage } from "./CreditsPage";
import { ExemptBilling } from "./ExemptBilling";
import { RentDue } from "./RentDue";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("cr.") || k.startsWith("emp.role.") || k === "emp.status.archived"));
const API = { balance_paise: 8850, balance_text: "₹88.50", minutes_estimate: 17, plan_id: "pay_per_use", plan_name: "Pay per use", low: false, topup_available: true, free_start_granted: false, free_start_left_paise: 0, included_minutes: 0, included_minutes_left: 0, subscription: null };
const RENT = { next_rent_paise: 49900, next_rent_due_on: "2027-01-18", rent_shortfall_paise: 41100 };
const LINE = "₹499 is due on 18 January. Add ₹411 before then to keep your number.";
const OPTIONS: TopupOptions = { gstPercent: 18, customMin: 100, customMax: 100000, mode: "fake", checkoutReady: true, presets: [{ addedPaise: 100000, gstPaise: 18000, totalPaise: 118000, addedText: "₹1,000", gstText: "", totalText: "" }] };
const TOPUPS = parseTopups({ items: [] });
const STATEMENT = parseStatement({ items: [], has_more: false, balance_text: "₹88.50" });
const E1 = "22222222-2222-4222-8222-222222222222";
const USAGE = {
  days: 30, total_spent_paise: 51150, total_spent_text: "₹511.50",
  employees: [{ employee_id: E1, name: "Assistant", role: "sales", is_default: true, status: "on", spent_paise: 1250, spent_text: "₹12.50", calls: 5, minutes: 2.5, avg_paise_per_call: 250, avg_per_call_text: "₹2.50", avg_call_seconds: 30, share: 0.0244 }],
  searches: { spent_paise: 0, spent_text: "₹0", searches: 0, share: 0 }, balance_paise: 8850, balance_text: "₹88.50", daily_spend_paise: 500, runway_days: 17, runway_text: "about 17 days", spent_24h_paise: 0, spent_24h_text: "₹0", calls_30d: 5, last_top_up: null,
};
const actions = { create: vi.fn(), confirm: vi.fn(), fail: vi.fn(), statement: vi.fn() };
const page = (balance: BillingBalance | null, usage: unknown = USAGE) =>
  render(<CreditsPage words={words} lang="en" base="/app/tenants/t1" tab="overview" help={null} balance={balance} options={OPTIONS} topups={TOPUPS as readonly Topup[]} statement={STATEMENT} owner actions={actions} usage={parseUsageByEmployee(usage)} usageDays={30} />);
const part = (p: string) => document.querySelector(`[data-part="${p}"]`) as HTMLElement | null;

describe("the rent warning reads the API's three fields only (C1's #1709, app audit item 12)", () => {
  it("is there only when the shortfall is above 0 and the rent and its day are sent", () => {
    expect(parseRentDue(RENT)).toEqual({ duePaise: 49900, dueOn: "2027-01-18", shortfallPaise: 41100 });
    expect(parseRentDue({ ...RENT, rent_shortfall_paise: 0 })).toBeNull(); // the balance covers it
  });
  it.each([
    ["rent_shortfall_paise", { next_rent_paise: 49900, next_rent_due_on: "2027-01-18" }],
    ["next_rent_paise", { next_rent_due_on: "2027-01-18", rent_shortfall_paise: 41100 }],
    ["next_rent_due_on", { next_rent_paise: 49900, rent_shortfall_paise: 41100 }],
    ["a text amount", { ...RENT, rent_shortfall_paise: "41100" }],
    ["a fraction", { ...RENT, next_rent_paise: 499.5 }],
    ["a null rent", { ...RENT, next_rent_paise: null }],
    ["a time instead of a day", { ...RENT, next_rent_due_on: "2027-01-18T00:00:00Z" }],
    ["a day that is not one", { ...RENT, next_rent_due_on: "2027-13-40" }],
  ])("missing or odd %s: no warning (the page as it was)", (_n, json) => {
    expect(parseRentDue(json)).toBeNull();
  });
  it("is written with the app's rupee and date words, in the person's language, from the API's amounts (nothing worked out)", () => {
    const rent = parseRentDue({ next_rent_paise: 49950, next_rent_due_on: "2027-01-18", rent_shortfall_paise: 7 })!;
    render(<RentDue rent={rent} lang="en" words={wordsFor("en", ["cr.rent."])} />);
    expect(part("rent-due")?.textContent).toBe("₹499.50 is due on 18 January. Add ₹0.07 before then to keep your number.");
    cleanup();
    render(<RentDue rent={rent} lang="te" words={wordsFor("te", ["cr.rent."])} />);
    expect(part("rent-due")?.textContent).toContain("18 జనవరి");
  });
  it("Billing shows it from GET /billing/balance; without the fields it is not there", () => {
    page(parseBillingBalance({ ...API, ...RENT }));
    expect(part("rent-due")?.textContent).toBe(LINE);
    cleanup();
    page(parseBillingBalance(API));
    expect(part("rent-due")).toBeNull();
  });
});

describe("billing exempt (C1's #1709 exempt on GET /billing/balance, app audit item 9)", () => {
  it("exempt === true: 'Calls are free for you' and no low-balance line, whatever low says", () => {
    page(parseBillingBalance({ ...API, exempt: true, low: true, ...RENT }));
    expect(part("exempt")?.textContent).toBe("Calls are free for you");
    expect(part("low-balance")).toBeNull();
    expect(part("rent-due")).toBeNull();
  });
  it.each([
    ["missing", {}],
    ["false", { exempt: false }],
    ["a text", { exempt: "true" }],
    ["1", { exempt: 1 }],
  ])("exempt %s: never 'free', and the low-balance line stays as today", (_n, over) => {
    page(parseBillingBalance({ ...API, low: true, ...over }));
    expect(part("exempt")).toBeNull();
    expect(part("low-balance")).not.toBeNull();
    expect(document.body.textContent).not.toMatch(/free for you/i);
  });
  it("the menu's balance: exempt === true is never low and never asks to pay; anything else keeps the API's words", () => {
    expect(parseBalance({ ...API, exempt: true, low: true })).toMatchObject({ low: false, topupAvailable: false, exempt: true, exemptSaid: true });
    const plain = parseBalance({ ...API, low: true })!;
    expect(plain).toMatchObject({ low: true, topupAvailable: true });
    expect("exempt" in plain || "exemptSaid" in plain).toBe(false);
    expect(parseBalance({ ...API, low: true, exempt: "yes" })).toMatchObject({ low: true });
    // the older plan rule stays: exempt by plan, but not said by the API (the early-access page stays as it was)
    const plan = parseBalance({ ...API, plan_id: "early_access" })!;
    expect(plan.exempt).toBe(true);
    expect(plan.exemptSaid).toBeUndefined();
  });
  it("an exempt shop's Billing page never says 'early access', in any language (planner, review of #1709)", () => {
    for (const lang of LANGS) {
      const d = appDict(lang) as Record<string, string>;
      render(<ExemptBilling words={wordsFor(lang, ["cr.exempt."])} lang={lang} />);
      const text = document.body.textContent ?? "";
      expect(text, lang).toContain(d["cr.exempt.title"]);
      expect(text, lang).not.toMatch(/early access|ఎర్లీ|अर्ली|ಅರ್ಲಿ/i);
      expect(text, lang).not.toContain(d["ea.title"]);
      cleanup();
    }
  });
});

describe("Spending by employee: the phone number's rent row (C1's #1709, app audit item 10)", () => {
  const RENT_ROW = { label: "Phone number rent", spent_paise: 49900, spent_text: "₹499", share: 0.9756 };
  it("adds a row with the API's own label, amount text and share, so the rows add up to the total", () => {
    page(parseBillingBalance(API), { ...USAGE, rent: RENT_ROW });
    const row = document.querySelector('[data-row="rent"]') as HTMLElement;
    expect(row.querySelector("th")?.textContent).toBe("Phone number rent");
    expect(row.textContent).toContain("₹499");
    expect(row.textContent).toContain("98%");
  });
  it.each([
    ["missing", undefined],
    ["null", null],
    ["without spent_text", { label: "Phone number rent", spent_paise: 49900, share: 0.9756 }],
    ["with a share above 1", { ...RENT_ROW, share: 4 }],
    ["with a text amount", { ...RENT_ROW, spent_paise: "49900" }],
  ])("rent %s: no row, and the page still loads", (_n, rent) => {
    const usage = parseUsageByEmployee({ ...USAGE, ...(rent === undefined ? {} : { rent }) });
    expect(usage.rent).toBeUndefined();
    page(parseBillingBalance(API), { ...USAGE, ...(rent === undefined ? {} : { rent }) });
    expect(document.querySelector('[data-row="rent"]')).toBeNull();
    expect(document.querySelector('[data-row="total"]')).not.toBeNull();
  });
  it("the pace is the API's runway (calls and searches only, C1's count): shown as sent", () => {
    page(parseBillingBalance(API));
    expect(part("runway")?.textContent).toContain("17");
  });
});
