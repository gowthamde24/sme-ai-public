import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { AiUsage } from "@/lib/api/ai-usage";
import type { UsageByEmployee } from "@/lib/api/usage-by-employee";

import { UsageView } from "./UsageView";

afterEach(cleanup);
const ai = (over: Partial<AiUsage> = {}): AiUsage => ({ today_percent: 42, month_percent: 18, resets_at_today: "2026-12-05T18:30:00Z", resets_at_month: "2027-01-01T18:30:00Z", state: "ok", ...over });
const emp = (over: Record<string, unknown>) => ({ employeeId: "e", name: "Vijaya", role: "assistant", isDefault: false, status: "active", spentPaise: 0, spentText: "", calls: 0, minutes: 0, avgPaisePerCall: null, avgPerCallText: null, share: null, ...over });
const people = (employees: unknown[]) => ({ days: 30, employees }) as unknown as UsageByEmployee;

describe("UsageView", () => {
  it("says how much of today's and this period's AI limit is used, in plain words, and when it starts again (the period does not follow the month: app audit 22 Dec, item 16)", () => {
    render(<UsageView ai={ai()} people={people([])} />);
    const meters = document.querySelectorAll("[data-part=usage-meter]");
    expect(meters).toHaveLength(2);
    expect(meters[0]).toHaveTextContent("Today");
    expect(meters[0]).toHaveTextContent("42% of today's AI limit used");
    expect(meters[1]).toHaveTextContent("This period");
    expect(meters[1]).toHaveTextContent("Until 2 Jan");
    expect(meters[1]).not.toHaveTextContent("month");
    expect(meters[1]).toHaveTextContent("18% of this period's AI limit used");
    expect(meters[0]).toHaveTextContent("Starts again 6 Dec, 12 am");
    expect(document.querySelector("[data-part=usage-state]")).toHaveTextContent("Plenty left.");
  });
  it("a warning, the light mode and a pause each have their own plain sentence", () => {
    for (const [state, text] of [["warn", "Getting close to the limit."], ["light", "simpler answers"], ["paused", "Quotes, orders and follow-ups keep working"]] as const) {
      cleanup();
      render(<UsageView ai={ai({ state })} people={null} />);
      expect(document.querySelector("[data-part=usage-state]")).toHaveTextContent(text);
    }
  });
  it("lists each team member's calls and minutes with a total, and shows no money at all", () => {
    render(<UsageView ai={ai()} people={people([emp({ employeeId: "a", name: "Vijaya", isDefault: true, calls: 58, minutes: 144.4, spentText: "₹99.00" }), emp({ employeeId: "b", name: "Follow-up", calls: 21, minutes: 36.2 })])} />);
    const rows = [...document.querySelectorAll<HTMLElement>("[data-part=usage-person]")];
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Vijaya");
    expect(within(rows[0]).getByText("main")).toHaveAttribute("data-part", "usage-main"); // a small tag, the name is never repeated in words
    expect(rows[1].querySelector("[data-part=usage-main]")).toBeNull();
    expect(rows[0]).toHaveTextContent("58 calls · 144 min");
    expect(document.querySelector("[data-part=usage-total]")).toHaveTextContent("In all: 79 calls · 181 minutes");
    expect(document.body.textContent).not.toMatch(/₹|paise|rupee/i);
  });
  it("no calls in the time says so; a read that failed says so in its own place", () => {
    render(<UsageView ai={null} people={people([emp({ calls: 0 })])} />);
    expect(document.querySelector("[data-part=usage-none]")).toHaveTextContent("No calls in these 30 days.");
    expect(screen.getAllByText("Could not be read just now.")).toHaveLength(1);
    cleanup();
    render(<UsageView ai={ai()} people={null} />);
    expect(screen.getAllByText("Could not be read just now.")).toHaveLength(1);
  });
});

import { plainWhen } from "./UsageView";
describe("dates in plain words (owner's audit, 9 Dec 2026)", () => {
  it("India time, day and month, the hour in am/pm; the minutes only when not zero; never the computer's 2026-12-10 0:00", () => {
    expect(plainWhen("2026-12-09T18:30:00Z")).toBe("10 Dec, 12 am");
    expect(plainWhen("2026-12-09T19:00:00Z")).toBe("10 Dec, 12:30 am");
    expect(plainWhen("2026-12-09T19:00:00Z", "te")).not.toMatch(/2026|-/);
    expect(plainWhen("not a date")).toBe("");
  });
});
