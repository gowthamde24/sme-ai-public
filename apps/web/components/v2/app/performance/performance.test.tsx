import { readFileSync } from "node:fs";
import { join } from "node:path";

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

// the chart chunk is drawn at once in a unit test
vi.mock("../report-v6/Lazy", async () => ({ EnquiryChart: (await import("../report-v6/charts")).EnquiryChart, SalesChart: (await import("../report-v6/charts")).SalesChart, PrintButton: (await import("../report-v6/charts")).PrintButton }));

import type { MoreRead } from "@/app/app/tenants/[tenantId]/performance/more-data";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { parsePerformance } from "@/lib/api/performance";
import { lastDays } from "@/lib/reports-v6/period";
import { enquiryFigures, heatmap, salesFigures, visitFigures, type CallLike } from "@/lib/reports-v6/series";

import { makeT } from "../words";
import { PerformanceView, performanceHref, speedText, type PerformanceViewProps } from "./PerformanceView";

afterEach(cleanup);
const words = (lang: Lang) => wordsFor(lang, ["perf.", "rv6.", "ld.source."]);
const BASE = "/app/tenants/t1";
const NOW = Date.parse("2026-11-13T06:30:00Z");
const PERIOD = lastDays(30, NOW);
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
  by_day: [day(11, 0, 0), day(12, 4, 1), day(13, 3, 2)],
};
const EMPTY = { ...BODY, calls: { total: 0, answered: 0, qualified: 0, callbacks: 0, answer_rate: null, qualified_rate: null }, never_reached: 0, speed_to_first_call_median_s: null, avg_attempts_to_reach: null, funnel: { received: 0, dialed: 0, answered: 0, qualified: 0, visit_booked: 0 }, by_day: [day(12, 0, 0), day(13, 0, 0)] };
const at = (n: number) => PERIOD.days[n];
const LEADS = [{ createdAt: `${at(2)}T05:00:00Z`, source: "instagram" }, { createdAt: `${at(2)}T06:00:00Z`, source: "instagram" }, { createdAt: `${at(20)}T06:00:00Z`, source: null }, { createdAt: `${PERIOD.previous.to}T05:00:00Z`, source: "instagram" }];
const VISITS = [
  { date: at(5), status: "booked", outcome: "bought", order_id: "o1" },
  { date: at(29), status: "booked", outcome: null, order_id: null },
  { date: PERIOD.previous.to, status: "booked", outcome: null, order_id: null },
];
const CALLS: CallLike[] = Array.from({ length: 6 }, () => ({ createdAt: "2026-11-07T12:00:00Z", direction: "inbound" as const, costPaise: 500 }));
const more = (over: Partial<MoreRead["series"]> = {}, rest: Partial<MoreRead> = {}): MoreRead => ({
  series: { enquiries: enquiryFigures(LEADS, PERIOD), visits: visitFigures(VISITS, PERIOD), sales: salesFigures(VISITS, new Map([["o1", 24_000_000]]), PERIOD), callCostPaise: null, heat: heatmap(CALLS), heatCut: false, capped: false, beforeCut: false, ...over },
  sources: [{ source: "instagram", enquiries: 3, visits: 2, costPerVisitPaise: 18_000 }],
  quotes: 5,
  mock: false,
  ...rest,
});
const NOTHING = more({ enquiries: enquiryFigures([], PERIOD), visits: visitFigures([], PERIOD), sales: salesFigures([], new Map(), PERIOD), heat: heatmap([]) }, { sources: [], quotes: 0 });
const view = (body: unknown | null, over: Partial<PerformanceViewProps> = {}) =>
  render(<PerformanceView words={words("en")} lang="en" base={BASE} businessName="Sri Lakshmi Silks" data={body ? parsePerformance(body) : null} more={more()} full period={PERIOD} sourceNames={{ instagram: "Instagram ads" }} days={30} test={false} {...over} />);
const part = (p: string) => document.querySelector(`[data-part="${p}"]`) as HTMLElement;
const stat = (id: string) => document.querySelector(`[data-stat="${id}"]`) as HTMLElement;
const folded = () => part("perf-more") as HTMLDetailsElement;

describe("Performance: the four first numbers", () => {
  it("are people who asked, calls answered, visits booked and sales from visits, each with what it counts", () => {
    view(BODY);
    expect([...part("perf-first").querySelectorAll("[data-stat]")].map((e) => e.getAttribute("data-stat"))).toEqual(["asked", "answered", "visits", "sales"]);
    expect(stat("asked")).toHaveTextContent("People who asked3New people who contacted you. Junk and lists you added are not counted.");
    expect(stat("answered")).toHaveTextContent("Calls answered3All calls");
    expect(stat("visits")).toHaveTextContent("Visits booked2");
    expect(stat("sales")).toHaveTextContent("Sales from visits₹2,40,000");
  });
  it("a real 0 stays when the shop has something else", () => {
    view(BODY, { more: NOTHING });
    expect(stat("visits")).toHaveTextContent("Visits booked0");
    expect(stat("sales")).toHaveTextContent("₹0");
  });
  it("a number that could not be read says so, never 0", () => {
    view(null);
    expect(stat("answered")).toHaveTextContent("Calls answered–Not available yet");
    expect(stat("asked")).toHaveTextContent("People who asked3");
    cleanup();
    view(BODY, { more: more({ visits: null, sales: null }) });
    expect(stat("visits")).toHaveTextContent("–Not available yet");
  });
  it("Sales sees the calls only (visits' money stays the Owner's and the Admins')", () => {
    view(BODY, { more: null, full: false });
    expect([...part("perf-first").querySelectorAll("[data-stat]")].map((e) => e.getAttribute("data-stat"))).toEqual(["all", "answered"]);
    expect(stat("all")).toHaveTextContent("All new leads4Everyone new in these days, with junk and lists you added");
    expect(document.body.textContent).not.toContain("₹");
  });
  it("says how many sales are not in the sum", () => {
    view(BODY, { more: more({ sales: salesFigures(VISITS, new Map(), PERIOD) }) });
    expect(stat("sales")).toHaveTextContent("Sales we could not count yet: 1");
  });
});

describe("Performance: See more", () => {
  it("is folded, holds everything else and opens for the PDF", () => {
    view(BODY);
    expect(folded().open).toBe(false);
    expect(folded()).toHaveAttribute("data-print-open");
    for (const p of ["perf-tiles", "perf-funnel", "perf-days-chart", "chart", "sources", "compare", "heatmap", "sales"]) expect(folded().contains(part(p)), p).toBe(true);
    expect(folded().contains(part("perf-first"))).toBe(false);
  });
  it("says each number in plain words, and none of the hard ones", () => {
    view(BODY);
    expect(stat("picked")).toHaveTextContent("How many picked up50%Of all the calls we made");
    expect(stat("interested")).toHaveTextContent("Interested2Answered calls");
    expect(stat("later")).toHaveTextContent("Asked us to call later1");
    expect(stat("unreached")).toHaveTextContent("Could not reach1People we called 3 times or more");
    expect(stat("fast")).toHaveTextContent("How quickly we called2 minNew leads only");
    expect(stat("tries")).toHaveTextContent("Calls until someone picked up1.5New leads only");
    expect(stat("quotes")).toHaveTextContent("Quotes made5");
    expect(stat("bought")).toHaveTextContent("Visits that ended in a sale1");
    expect(document.body.textContent).not.toMatch(/Qualified|Answer rate|Speed to first call|Average tries|Never reached|enquiries came in/);
  });
  it("no two numbers with one name differ", () => {
    view(BODY);
    const seen = new Map<string, string>();
    const add = (name: string, value: string) => {
      if (seen.has(name)) expect(value, name).toBe(seen.get(name));
      seen.set(name, value);
    };
    for (const s of document.querySelectorAll("[data-stat]")) add(s.children[0].textContent ?? "", s.children[1].textContent ?? "");
    for (const r of part("perf-funnel").querySelectorAll("[data-row]")) add(r.children[0].textContent ?? "", r.querySelector("b")?.textContent ?? "");
    expect(seen.get("People who asked")).toBe("3");
    expect(seen.get("All new leads")).toBe("4");
    const sum = [...part("sources").querySelectorAll("[data-row] b")].reduce((n, b) => n + Number(b.textContent), 0);
    expect(sum, "where they came from adds up to the same people").toBe(3);
    expect(seen.size).toBeGreaterThan(12);
  });
  it("the part about new leads says it counts people, and draws its bars in order", () => {
    view(BODY);
    expect(part("perf-funnel")).toHaveTextContent("This counts people, and only the ones who first came in these days");
    const rows = [...part("perf-funnel").querySelectorAll("[data-row]")];
    expect(rows.map((s) => s.querySelector("b")?.textContent)).toEqual(["4", "3", "2", "1", "1"]);
    expect(rows.map((s) => (s.querySelector("span span") as HTMLElement).style.width)).toEqual(["100%", "75%", "50%", "25%", "25%"]);
  });
  it("leaves out what has nothing under it", () => {
    view({ ...EMPTY, calls: { ...EMPTY.calls, total: 1 } }, { more: NOTHING });
    expect(part("perf-tiles")).toBeNull();
    for (const p of ["perf-funnel", "chart", "sources", "compare", "heatmap", "sales"]) expect(part(p), p).toBeNull();
    expect(part("perf-days-chart")).not.toBeNull();
    expect(document.body.textContent).not.toMatch(/ -$|–/);
  });
  it("calls each day: one column a day, with words that are right for one call too", () => {
    view({ ...BODY, by_day: [day(12, 4, 1), day(13, 1, 1)] });
    const cols = [...part("perf-bars").querySelectorAll("li")];
    expect(cols.map((x) => x.getAttribute("aria-label"))).toEqual(["12 Nov: calls 4, answered 1", "13 Nov: calls 1, answered 1"]);
  });
  it("where people came from, what a visit cost, and the days before", () => {
    view(BODY);
    expect([...part("sources").querySelectorAll("[data-row]")].map((r) => r.textContent)).toEqual(["Instagram ads2", "Other1"]);
    expect(part("cost-per-visit")).toHaveTextContent("Instagram ads₹180 per visit");
    expect(part("compare")).toHaveTextContent("Compared with the 30 days before");
    expect(part("compare").querySelector('[data-row="visits"]')).toHaveTextContent("Visits booked1 more");
  });
  it("a source with visits and no cost points to where the cost is added", () => {
    view(BODY, { more: more({}, { sources: [{ source: "instagram", enquiries: 3, visits: 2, costPerVisitPaise: null, costPerLeadPaise: null }] }) });
    expect(screen.getByRole("link", { name: "Add what a lead costs you.", hidden: true })).toHaveAttribute("href", `${BASE}/lead-sources`);
  });
  it("the per-day chart has a table for screen readers; a cut list says so", () => {
    view(BODY, { more: more({ capped: true, beforeCut: true }) });
    expect(stat("asked")).toHaveTextContent("People who asked3+Showing the newest enquiries");
    expect(part("sources")).toHaveTextContent("Showing the newest enquiries");
    expect(within(part("chart")).getAllByRole("row", { hidden: true })).toHaveLength(31);
    expect(part("chart")).toHaveTextContent("Showing the newest enquiries");
    expect(part("compare").querySelector('[data-row="asked"]')).toBeNull();
  });
  it("sales are not compared when an order of either time could not be found", () => {
    const bought = [...VISITS, { date: PERIOD.previous.to, status: "booked", outcome: "bought", order_id: "o0" }];
    const row = () => part("compare").querySelector('[data-row="sales"]');
    view(BODY, { more: more({ sales: salesFigures(bought, new Map([["o1", 24_000_000], ["o0", 4_000_000]]), PERIOD) }) });
    expect(row()).toHaveTextContent("Sales from visits₹2,00,000 more");
    cleanup();
    const cut = [...bought, { date: PERIOD.previous.to, status: "booked", outcome: "bought", order_id: "old" }];
    view(BODY, { more: more({ sales: salesFigures(cut, new Map([["o1", 24_000_000], ["o0", 4_000_000]]), PERIOD) }) });
    expect(row()).toBeNull();
  });
  it("the business type's own reports are its last part", () => {
    view(BODY, { packReports: <p data-part="own">own</p> });
    expect(folded().contains(part("own"))).toBe(true);
  });
});

describe("Performance: a new shop, and the choices", () => {
  it("nothing at all: one sentence, no tiles, no PDF; the days and the test calls can still be chosen", () => {
    view(EMPTY, { more: NOTHING });
    expect(part("perf-none")).toHaveTextContent("Nothing in the last 30 days yet. Your numbers will show here after the first enquiry or call.");
    expect(document.querySelectorAll("[data-stat]")).toHaveLength(0);
    expect(part("perf-more")).toBeNull();
    expect(screen.queryByRole("button", { name: "Download PDF" })).toBeNull();
    expect(part("perf-test")).toHaveTextContent("Test calls are left out. Show them");
  });
  it("nothing is only said when it is known: a part that could not be read is not 'nothing'", () => {
    view(EMPTY, { more: more({ visits: null, sales: null }) });
    expect(part("perf-none")).toBeNull();
    cleanup();
    view(EMPTY, { more: { ...NOTHING, quotes: null } });
    expect(part("perf-none"), "the quotes could not be read").toBeNull();
    cleanup();
    view(EMPTY, { more: null });
    expect(part("perf-none"), "the Owner's part could not be read").toBeNull();
    cleanup();
    view({ ...EMPTY, funnel: { ...EMPTY.funnel, received: 5 } }, { more: NOTHING });
    expect(part("perf-none"), "an added list is something").toBeNull();
  });
  it("neither read worked: it says so and draws no numbers", () => {
    view(null, { more: null });
    expect(part("perf-na")).toHaveTextContent("Performance is not available just now");
    expect(document.querySelectorAll("[data-stat]")).toHaveLength(0);
  });
  it("7, 30 and 90 days are links that keep '?test=1'; Download PDF stays", () => {
    view(BODY, { days: 7, test: true });
    const links = within(screen.getByRole("navigation", { name: "Time period" })).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([`${BASE}/performance?days=7&test=1`, `${BASE}/performance?test=1`, `${BASE}/performance?days=90&test=1`]);
    expect(links[0]).toHaveAttribute("aria-current", "page");
    expect(within(part("perf-test")).getByRole("link", { name: "Leave them out" })).toHaveAttribute("href", `${BASE}/performance?days=7`);
    expect(screen.getByRole("button", { name: "Download PDF" })).toBeInTheDocument();
  });
  it("Download PDF unfolds See more, prints, and folds it again", async () => {
    const print = vi.fn();
    vi.stubGlobal("print", print);
    view(BODY);
    screen.getByRole("button", { name: "Download PDF" }).click();
    expect(folded().open).toBe(true);
    await vi.waitFor(() => expect(print).toHaveBeenCalledTimes(1));
    window.dispatchEvent(new Event("afterprint"));
    expect(folded().open).toBe(false);
    vi.unstubAllGlobals();
  });
  it("keeps the address short: 30 days without test calls is the page itself", () => {
    expect(performanceHref(BASE, 30, false)).toBe(`${BASE}/performance`);
    expect(performanceHref(BASE, 90, false)).toBe(`${BASE}/performance?days=90`);
  });
  it("one of a unit is singular in every language", () => {
    const say = (lang: Lang) => [1, 60, 3600, 7200].map((s) => speedText(s, makeT(words(lang))));
    expect(say("en")).toEqual(["1 s", "1 min", "1 h", "2 h"]);
    expect(say("te")).toEqual(["1 సెకను", "1 నిమిషం", "1 గంట", "2 గంటలు"]);
    expect(say("hi")).toEqual(["1 सेकंड", "1 मिनट", "1 घंटा", "2 घंटे"]);
    expect(say("kn")).toEqual(["1 ಸೆಕೆಂಡ್", "1 ನಿಮಿಷ", "1 ಗಂಟೆ", "2 ಗಂಟೆ"]);
  });
  it.each(["te", "hi", "kn"] as const)("%s: no raw key and no English word of the page is left", (lang) => {
    view(BODY, { words: words(lang), lang });
    expect(document.body.textContent).not.toMatch(/perf\.|rv6\.|\{\w+\}|See more|People who/);
  });
});

describe("Performance: no underlined text links (owner, 28 Dec 2026)", () => {
  it("draws its links as buttons", () => {
    const src = readFileSync(join(__dirname, "PerformanceView.tsx"), "utf8");
    expect(src).not.toMatch(/underline underline-offset/);
  });
});
