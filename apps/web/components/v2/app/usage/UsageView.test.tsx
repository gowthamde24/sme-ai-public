import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { AiUsage } from "@/lib/api/ai-usage";
import type { UsageByEmployee } from "@/lib/api/usage-by-employee";

import { AiLimit } from "./AiLimit";
import { UsageView } from "./UsageView";

afterEach(cleanup);
const ai = (over: Partial<AiUsage> = {}): AiUsage => ({ today_percent: 42, month_percent: 18, resets_at_today: "2026-12-05T18:30:00Z", resets_at_month: "2027-01-01T18:30:00Z", state: "ok", ...over });
const emp = (over: Record<string, unknown>) => ({ employeeId: "e", name: "Vijaya", role: "assistant", isDefault: false, status: "active", spentPaise: 0, spentText: "", calls: 0, minutes: 0, avgPaisePerCall: null, avgPerCallText: null, share: null, ...over });
const people = (employees: unknown[]) => ({ days: 30, employees }) as unknown as UsageByEmployee;

describe("UsageView", () => {
  it("shows nothing about the limit below 80%: no bar, no percentage", () => {
    render(<UsageView ai={ai({ today_percent: 79 })} people={people([])} />);
    expect(document.querySelector("[data-part=ai-limit]")).toBeNull();
    expect(document.body.textContent).not.toContain("%");
  });
  it("from 80% on: a bar for the window that is near, what happens at 100%, when it starts again, and that phone calls are not in it", () => {
    render(<UsageView ai={ai({ today_percent: 84, state: "warn" })} people={null} />);
    const bars = screen.getAllByRole("progressbar");
    expect(bars).toHaveLength(1);
    expect(bars[0]).toHaveAccessibleName("84% of today's AI limit used");
    expect(bars[0]).toHaveAttribute("aria-valuenow", "84");
    expect(bars[0]).toHaveAttribute("aria-valuetext", "84%");
    const box = document.querySelector("[data-part=ai-limit]");
    expect(box).toHaveTextContent("Starts again 6 Dec, 12 am");
    expect(box).toHaveTextContent("At the limit your assistant still answers you in the app, but the answers can be simpler.");
    expect(box).toHaveTextContent("Phone calls with your customers are not part of this limit.");
  });
  it("both windows near: both bars, the period with its day", () => {
    render(<AiLimit ai={ai({ today_percent: 100, month_percent: 91, state: "light" })} />);
    expect(screen.getAllByRole("progressbar").map((b) => b.getAttribute("aria-valuenow"))).toEqual(["100", "91"]);
    expect(document.querySelector("[data-window=period]")).toHaveTextContent("Starts again 2 Jan");
    expect(document.querySelector("[data-part=ai-limit]")).toHaveTextContent("The limit is reached. Your assistant still answers you");
  });
  it("paused is said even when neither window is near (the owner's own lower cap)", () => {
    render(<AiLimit ai={ai({ state: "paused" })} />);
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(document.querySelector("[data-part=ai-limit]")).toHaveTextContent("help in the app has stopped until it starts again");
    expect(document.querySelector("[data-part=ai-limit]")).toHaveTextContent("Starts again 6 Dec, 12 am");
  });
  it("lists each team member's calls and minutes with a total, and shows no money at all", () => {
    render(<UsageView ai={ai()} people={people([emp({ employeeId: "a", name: "Vijaya", isDefault: true, calls: 58, minutes: 144.4, spentText: "₹99.00" }), emp({ employeeId: "b", name: "Follow-up", calls: 21, minutes: 36.2 })])} />);
    const rows = [...document.querySelectorAll<HTMLElement>("[data-part=usage-person]")];
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Vijaya");
    expect(within(rows[0]).getByText("main")).toHaveAttribute("data-part", "usage-main"); // a small tag, the name is never repeated in words
    expect(rows[1].querySelector("[data-part=usage-main]")).toBeNull();
    expect(rows[0]).toHaveTextContent("Answered calls: 58 · 144 min");
    expect(document.querySelector("[data-part=usage-total]")).toHaveTextContent("Answered calls in all: 79 · 181 minutes");
    expect(document.querySelector("[data-part=usage-not-counted]")).toHaveTextContent("Missed calls and test calls are not counted.");
    expect(document.body.textContent).not.toMatch(/₹|paise|rupee/i);
  });
  it("a shop whose calls are free is told no count and no 'none' (the API counts charged calls only): only the way to its calls", () => {
    render(<UsageView ai={ai()} callsHref="/app/tenants/t/calls" />);
    expect(screen.getByRole("link", { name: "See your calls" })).toHaveAttribute("href", "/app/tenants/t/calls");
    expect(document.body.textContent).toBe("See your calls");
  });
  it("no calls in the time says so; a read that failed says so in its own place", () => {
    render(<UsageView ai={null} people={people([emp({ calls: 0 })])} />);
    expect(document.querySelector("[data-part=usage-none]")).toHaveTextContent("No answered calls in these 30 days.");
    expect(screen.queryByText("Could not be read just now.")).toBeNull();
    cleanup();
    render(<UsageView ai={ai()} people={null} />);
    expect(screen.getAllByText("Could not be read just now.")).toHaveLength(1);
  });
});

import { plainWhen } from "./plain-when";
describe("dates in plain words (owner's audit, 9 Dec 2026)", () => {
  it("India time, day and month, the hour in am/pm; the minutes only when not zero; never the computer's 2026-12-10 0:00", () => {
    expect(plainWhen("2026-12-09T18:30:00Z")).toBe("10 Dec, 12 am");
    expect(plainWhen("2026-12-09T19:00:00Z")).toBe("10 Dec, 12:30 am");
    expect(plainWhen("2026-12-09T19:00:00Z", "te")).not.toMatch(/2026|-/);
    expect(plainWhen("not a date")).toBe("");
  });
});
