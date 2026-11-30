import { afterEach, describe, expect, it, vi } from "vitest";

import { getUsageByEmployee, parseUsageByEmployee } from "./usage-by-employee";

const T = "11111111-1111-4111-8111-111111111111";
const E1 = "22222222-2222-4222-8222-222222222222";
afterEach(() => vi.unstubAllGlobals());

/** C1's docs/contracts/insights.md section 3, as the contract prints it. */
export const USAGE = {
  days: 30,
  total_spent_paise: 600,
  total_spent_text: "₹6",
  employees: [{ employee_id: E1, name: "Priya", role: "sales", is_default: true, status: "on", spent_paise: 550, spent_text: "₹5.50", calls: 3, minutes: 4.0, avg_paise_per_call: 183, avg_per_call_text: "₹1.83", avg_call_seconds: 80, share: 0.9167 }],
  searches: { spent_paise: 50, spent_text: "₹0.50", searches: 1, share: 0.0833 },
  balance_paise: 99400,
  balance_text: "₹994",
  daily_spend_paise: 43,
  runway_days: 2319,
  runway_text: "about 2319 days",
  spent_24h_paise: 300,
  spent_24h_text: "₹3",
  calls_30d: 3,
  last_top_up: { at: "2026-11-27T10:58:16Z", amount_paise: 100000, amount_text: "₹1,000" },
};

describe("the usage by employee read (C1's /billing/usage-by-employee)", () => {
  it("reads the contract's example", () => {
    const u = parseUsageByEmployee(USAGE);
    expect(u.days).toBe(30);
    expect(u.employees[0]).toMatchObject({ employeeId: E1, name: "Priya", role: "sales", isDefault: true, spentText: "₹5.50", calls: 3, minutes: 4, avgPerCallText: "₹1.83", share: 0.9167 });
    expect(u.searches).toEqual({ spentPaise: 50, spentText: "₹0.50", searches: 1, share: 0.0833 });
    expect(u.runwayDays).toBe(2319);
    expect(u.spent24hText).toBe("₹3");
    expect(u.lastTopUp).toEqual({ at: "2026-11-27T10:58:16Z", amountPaise: 100000, amountText: "₹1,000" });
  });
  it("keeps nothing-under-it as null: no runway when nothing was spent, no average without calls, no last top-up before the first", () => {
    const u = parseUsageByEmployee({ ...USAGE, daily_spend_paise: null, runway_days: null, runway_text: null, last_top_up: null, employees: [{ ...USAGE.employees[0], calls: 0, spent_paise: 0, spent_text: "₹0", avg_paise_per_call: null, avg_per_call_text: null, avg_call_seconds: null, share: null }] });
    expect(u.runwayDays).toBeNull();
    expect(u.runwayText).toBeNull();
    expect(u.lastTopUp).toBeNull();
    expect(u.employees[0]).toMatchObject({ avgPerCallText: null, avgCallSeconds: null, share: null });
  });
  it("refuses what is not the contract's shape (one bad row fails the whole read: no guessing)", () => {
    for (const body of [null, { ...USAGE, days: 14 }, { ...USAGE, employees: [{ ...USAGE.employees[0], employee_id: "x" }] }, { ...USAGE, employees: [{ ...USAGE.employees[0], spent_paise: -1 }] }, { ...USAGE, employees: "x" }, { ...USAGE, searches: null }, { ...USAGE, total_spent_text: 6 }, { ...USAGE, last_top_up: { at: "yesterday", amount_paise: 1, amount_text: "₹1" } }, { ...USAGE, employees: [{ ...USAGE.employees[0], share: 2 }] }]) {
      expect(() => parseUsageByEmployee(body), JSON.stringify(body).slice(0, 70)).toThrow();
    }
  });
  it("asks for the days with the person's token", async () => {
    const f = vi.fn(async () => new Response(JSON.stringify(USAGE), { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", f);
    await getUsageByEmployee("tok", T, 90);
    expect(String((f.mock.calls[0] as unknown[])[0])).toContain(`/v1/tenants/${T}/billing/usage-by-employee?days=90`);
  });
});
