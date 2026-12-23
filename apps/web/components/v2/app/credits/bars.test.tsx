import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import { LANGS } from "@/i18n/lang";
import { parseUsageByEmployee } from "@/lib/api/usage-by-employee";
import { parseBillingBalance } from "@/lib/billing-v6/balance";
import { daysToRent, parseNextRent, parseRentDue, rentHavePaise } from "@/lib/billing/rent-due";
import { enabledFeatures } from "@/lib/screens/features";

import { CreditsPage } from "./CreditsPage";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-23T06:00:00Z"));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllEnvs();
});

const API = { balance_paise: 8850, minutes_estimate: 17, plan_id: null, plan_name: null, low: false, topup_available: true, free_start_granted: false, free_start_left_paise: 0, included_minutes: 0, included_minutes_left: 0, subscription: null };
const SHORT = { next_rent_paise: 49900, next_rent_due_on: "2027-01-18", rent_shortfall_paise: 41050, rent_overdue: false };
const EMP = { employee_id: "22222222-2222-4222-8222-222222222222", name: "Assistant", role: "sales", is_default: true, status: "on", spent_paise: 1250, spent_text: "₹12.50", calls: 5, minutes: 2.5, avg_paise_per_call: 250, avg_per_call_text: "₹2.50", avg_call_seconds: 30, share: 0.0244 };
const USED = {
  days: 30, total_spent_paise: 51150, total_spent_text: "₹511.50", employees: [EMP], searches: { spent_paise: 0, spent_text: "₹0", searches: 0, share: 0 }, balance_paise: 8850, balance_text: "₹88.50", daily_spend_paise: 180, runway_days: 49, runway_text: "about 49 days",
  spent_24h_paise: 0, spent_24h_text: "₹0", calls_30d: 5, last_top_up: null, rent: { label: "Phone number and other charges", spent_paise: 49900, spent_text: "₹499", share: 0.9756 },
};
const page = (balance: object | null, used: object | null = USED, lang: "en" | "te" | "hi" | "kn" = "en") =>
  render(<CreditsPage words={wordsFor(lang, ["cr.", "emp.role."])} lang={lang} base="/app/tenants/t1" help={null} balance={balance ? parseBillingBalance({ ...API, ...balance }) : null} debtPaise={null} options={null} topups={null} statement={null} owner={false} actions={{ create: vi.fn(), confirm: vi.fn(), fail: vi.fn(), statement: vi.fn() } as never} usage={used ? parseUsageByEmployee(used) : null} />);
const part = (p: string) => document.querySelector<HTMLElement>(`[data-part="${p}"]`);

describe("Next payment for your phone number", () => {
  it("a low balance: how much of the amount is there, what to add and by when, on a bar with the API's own maximum", () => {
    page(SHORT);
    const bar = screen.getByRole("progressbar", { name: "Next payment for your phone number" });
    expect([bar.getAttribute("aria-valuemin"), bar.getAttribute("aria-valuenow"), bar.getAttribute("aria-valuemax")]).toEqual(["0", "88.5", "499"]);
    expect(bar).toHaveAttribute("aria-valuetext", "₹88.50 of ₹499 is in your balance");
    expect(part("next-payment")).toHaveTextContent("₹88.50 of ₹499 is in your balance");
    expect(part("rent-due")).toHaveTextContent("₹499 is due on 18 January. Add ₹411 before then for your phone number.");
  });
  it("covered: full and calm, nothing to add", () => {
    page({ ...SHORT, balance_paise: 90000, rent_shortfall_paise: 0 });
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "499");
    expect(part("rent-due")).toBeNull();
    expect(part("next-payment")).toHaveTextContent("₹499 is due on 18 January. Your balance covers this payment.");
    expect(part("next-payment")).not.toHaveTextContent(/Add/);
  });
  it("a zero balance and a debt: an empty bar, never below zero", () => {
    page({ ...SHORT, balance_paise: 0, rent_shortfall_paise: 54900 });
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "0");
    expect(part("next-payment")).toHaveTextContent("₹0 of ₹499 is in your balance");
    expect(part("rent-due")).toHaveTextContent("Add ₹549 before then for your phone number.");
  });
  it("two numbers due on the same day: the API's sum", () => {
    page({ ...SHORT, next_rent_paise: 99800, rent_shortfall_paise: 90950 });
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuemax", "998");
    expect(part("next-payment")).toHaveTextContent("₹88.50 of ₹998");
  });
  it("a shop without a number, a free shop, and a field that is missing or odd: no card and no bar", () => {
    for (const b of [{ next_rent_paise: null, next_rent_due_on: null, rent_shortfall_paise: 0 }, { ...SHORT, exempt: true }, { next_rent_paise: 49900, next_rent_due_on: "2027-01-18" }, { ...SHORT, rent_shortfall_paise: "0" }, {}]) {
      page(b);
      expect(part("next-payment"), JSON.stringify(b)).toBeNull();
      expect(screen.queryByRole("progressbar")).toBeNull();
      cleanup();
    }
  });
  it("covered is no warning elsewhere: parseRentDue stays null, parseNextRent knows it", () => {
    const covered = { ...SHORT, rent_shortfall_paise: 0 };
    expect(parseRentDue(covered)).toBeNull();
    expect(rentHavePaise(parseNextRent(covered)!)).toBe(49900);
    expect(daysToRent(parseNextRent(covered)!)).toBe(26);
  });
  it("says its words in every language, with no English left in", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      page(SHORT, USED, lang);
      expect(part("next-payment")?.textContent, lang).not.toMatch(/[A-Za-z]{2,}/);
      expect(part("split")?.textContent, lang).not.toMatch(/[A-Za-z]{2,}/);
      cleanup();
    }
    expect(LANGS).toHaveLength(4);
  });
});

describe("how long the balance lasts", () => {
  it("is left out when the phone number's payment falls inside those days (49 days, due in 26)", () => {
    page(SHORT);
    expect(part("runway")).toBeNull();
  });
  it("stays when the payment is later, or when there is none", () => {
    page(SHORT, { ...USED, runway_days: 20 });
    expect(part("runway")).toHaveTextContent("about 20 days at this pace");
    cleanup();
    page({});
    expect(part("runway")).toHaveTextContent("about 49 days at this pace");
  });
  it("is left out when the balance, and so the payment, is not known", () => {
    page(null);
    expect(part("runway")).toBeNull();
  });
});

describe("What you used", () => {
  const split = () => [...document.querySelectorAll("[data-split]")].map((li) => li.textContent);
  it("one bar split into calls and the phone number, in rupees that add up to the total; no row for searches when there were none", () => {
    page(SHORT);
    expect(part("used-total")).toHaveTextContent("₹511.50 used in the last 30 days");
    expect(split()).toEqual(["Calls₹12.50", "Phone number and other charges₹499"]);
    expect(part("split")?.querySelectorAll("rect")).toHaveLength(2);
    expect(document.querySelector('[data-row="searches"]')).toBeNull();
    expect(document.querySelector("#usage")).toContainElement(part("spend"));
  });
  it("searches have their part and row when there were some", () => {
    page(SHORT, { ...USED, total_spent_paise: 51650, total_spent_text: "₹516.50", searches: { spent_paise: 500, spent_text: "₹5", searches: 10, share: 0.0097 } });
    expect(split()).toEqual(["Calls₹12.50", "Phone number and other charges₹499", "Lead Finder searches₹5"]);
    expect(document.querySelector('[data-row="searches"]')).not.toBeNull();
  });
  it("a new shop: one plain line, no bar", () => {
    page({}, { ...USED, total_spent_paise: 0, total_spent_text: "₹0", employees: [], runway_days: null, daily_spend_paise: null, calls_30d: 0, rent: null });
    expect(part("spend-none")).toHaveTextContent("Nothing spent in the last 30 days.");
    expect(part("split")).toBeNull();
  });
  it("only the phone number was paid, no call yet: it is shown, not 'nothing spent'", () => {
    page(SHORT, { ...USED, total_spent_paise: 49900, total_spent_text: "₹499", employees: [], rent: { ...USED.rent, share: 1 } });
    expect(split()).toEqual(["Phone number and other charges₹499"]);
  });
});

describe("the menu row Usage", () => {
  const on = (env: Record<string, string>) => {
    for (const [k, v] of Object.entries({ DESIGN_V6: "1", USAGE_SCREENS: "1", CREDITS_SCREENS: "1", EARLY_ACCESS: "", ...env })) vi.stubEnv(k, v);
    return enabledFeatures().includes("usage");
  };
  it("is gone while Usage is a part of Billing, and stays under free early access, where the menu has no Billing row", () => {
    expect(on({})).toBe(false);
    expect(on({ EARLY_ACCESS: "1" })).toBe(true);
    expect(on({ CREDITS_SCREENS: "" })).toBe(true);
  });
});
