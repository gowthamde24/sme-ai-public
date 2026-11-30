import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import { parsePerformance } from "@/lib/api/performance";

import { PerformanceView, performanceHref, speedText } from "./PerformanceView";
import { makeT } from "../words";

afterEach(cleanup);
const W = wordsFor("en", ["perf."]);
const BASE = "/app/tenants/t1";
const day = (n: number, calls: number, answered: number) => ({ day: `2026-11-${String(n).padStart(2, "0")}`, calls, answered, qualified: 0 });
const BODY = {
  days: 30,
  include_test: false,
  attempt_limit: 3,
  calls: { total: 7, answered: 3, qualified: 2, callbacks: 1, answer_rate: 0.5, qualified_rate: 0.6667 },
  never_reached: 1,
  speed_to_first_call_median_s: 100,
  avg_attempts_to_reach: 1.5,
  funnel: { received: 4, dialed: 3, answered: 2, qualified: 1, visit_booked: 1 },
  by_day: [day(25, 0, 0), day(26, 4, 1), day(27, 3, 2)],
};
const EMPTY = { ...BODY, calls: { total: 0, answered: 0, qualified: 0, callbacks: 0, answer_rate: null, qualified_rate: null }, never_reached: 0, speed_to_first_call_median_s: null, avg_attempts_to_reach: null, funnel: { received: 0, dialed: 0, answered: 0, qualified: 0, visit_booked: 0 }, by_day: [day(26, 0, 0), day(27, 0, 0)] };
const view = (body: unknown | null, over: { days?: 7 | 30 | 90; test?: boolean } = {}) => render(<PerformanceView words={W} lang="en" base={BASE} data={body ? parsePerformance(body) : null} days={over.days ?? 30} test={over.test ?? false} />);
const part = (p: string) => document.querySelector(`[data-part="${p}"]`) as HTMLElement;

describe("the Performance page", () => {
  it("has the seven cards with the API's numbers", () => {
    view(BODY);
    expect(part("perf-leads")).toHaveTextContent("Leads4came in");
    expect(part("perf-answered")).toHaveTextContent("Answered3Answer rate 50%");
    expect(part("perf-qualified")).toHaveTextContent("Qualified67%2 qualified calls");
    expect(part("perf-never")).toHaveTextContent("Never reached1Called at least 3 times");
    expect(part("perf-callbacks")).toHaveTextContent("Callbacks1");
    expect(part("perf-speed")).toHaveTextContent("Speed to first call2 min");
    expect(part("perf-attempts")).toHaveTextContent("Average tries1.5");
    expect(document.querySelector('[data-part="perf-none"]')).toBeNull();
  });
  it("shows '-' for a number with nothing under it, and says there are no calls yet (never invents)", () => {
    view(EMPTY);
    expect(part("perf-answered")).toHaveTextContent("Answered0Answer rate -");
    expect(part("perf-qualified")).toHaveTextContent("Qualified-");
    expect(part("perf-speed")).toHaveTextContent("Speed to first call-");
    expect(part("perf-attempts")).toHaveTextContent("Average tries-");
    expect(part("perf-none")).toHaveTextContent("No calls yet");
  });
  it("draws the funnel as bars in order with their numbers", () => {
    view(BODY);
    const steps = [...part("perf-funnel").querySelectorAll("[data-step]")];
    expect(steps.map((s) => s.getAttribute("data-step"))).toEqual(["received", "dialed", "answered", "qualified", "visit_booked"]);
    expect(steps.map((s) => s.querySelector("b")?.textContent)).toEqual(["4", "3", "2", "1", "1"]);
    const widths = steps.map((s) => (s.querySelector("span span") as HTMLElement).style.width);
    expect(widths).toEqual(["100%", "75%", "50%", "25%", "25%"]);
  });
  it("draws one column for each day with calls and answered, and a label a screen reader can read", () => {
    view(BODY);
    const cols = [...part("perf-bars").querySelectorAll("li")];
    expect(cols).toHaveLength(3);
    expect(cols[1]).toHaveAttribute("aria-label", "26 Nov: 4 calls, 1 answered");
    const bars = [...cols[1].querySelectorAll(":scope > span")] as HTMLElement[]; // the sized wrappers; each holds its coloured bar
    expect(bars.map((b) => b.style.height)).toEqual(["100%", "25%"]);
    expect([...cols[0].querySelectorAll(":scope > span")].map((b) => (b as HTMLElement).style.height)).toEqual(["0%", "0%"]);
    expect(part("perf-days-chart")).toHaveTextContent("25 Nov");
    expect(document.querySelector("svg")).toBeNull(); // no chart library
  });
  it("the 7 / 30 / 90 choice is three real links; the open one is marked, and '?test=1' is kept", () => {
    view(BODY, { days: 7, test: true });
    const nav = screen.getByRole("navigation", { name: "Time period" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((a) => a.textContent)).toEqual(["7 days", "30 days", "90 days"]);
    expect(links.map((a) => a.getAttribute("href"))).toEqual([`${BASE}/performance?days=7&test=1`, `${BASE}/performance?test=1`, `${BASE}/performance?days=90&test=1`]);
    expect(links[0]).toHaveAttribute("aria-current", "page");
  });
  it("one plain line leaves test calls out and links to show them (and back)", () => {
    view(BODY, { days: 90 });
    expect(part("perf-test")).toHaveTextContent("Test calls are left out. Show them");
    expect(within(part("perf-test")).getByRole("link", { name: "Show them" })).toHaveAttribute("href", `${BASE}/performance?days=90&test=1`);
    cleanup();
    view(BODY, { test: true });
    expect(part("perf-test")).toHaveTextContent("Test calls are included.");
    expect(within(part("perf-test")).getByRole("link", { name: "Leave them out" })).toHaveAttribute("href", `${BASE}/performance`);
  });
  it("an API without the route says so plainly and draws no numbers", () => {
    view(null);
    expect(part("perf-na")).toHaveTextContent("Performance is not available just now");
    expect(document.querySelector('[data-part="perf-cards"]')).toBeNull();
    expect(screen.getByRole("navigation", { name: "Time period" })).toBeInTheDocument();
  });
  it("says the time as 12 s, 3 min or 2 h; null is '-'", () => {
    const t = makeT(W);
    expect([12, 59.4, 60, 180, 3599, 7200, 5400, null].map((s) => speedText(s, t))).toEqual(["12 s", "59 s", "1 min", "3 min", "60 min", "2 h", "1.5 h", "-"]);
  });
  it("keeps the address short: 30 days without test calls is the page itself", () => {
    expect(performanceHref(BASE, 30, false)).toBe(`${BASE}/performance`);
    expect(performanceHref(BASE, 30, true)).toBe(`${BASE}/performance?test=1`);
    expect(performanceHref(BASE, 90, false)).toBe(`${BASE}/performance?days=90`);
  });
});
