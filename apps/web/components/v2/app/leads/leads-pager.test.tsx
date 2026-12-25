import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { pagerOf } from "@/app/app/tenants/[tenantId]/lead-desk/v6";
import { appDict } from "@/i18n/app";
import { chipCounts } from "@/lib/leads-v6/chips";
import type { LeadRow } from "@/lib/leads-v6/rows";

import { LeadsV6, type LeadsV6Props } from "./LeadsV6";
import { pageNumbers } from "./LeadsPager";

/** The Leads list showed 25 of 71 with no visible way on and "all (25)" (owner, 25 Dec 2026): numbered pages and the true total with the API's total; Next / First page without it; chip numbers only when everything is on one page. */
afterEach(cleanup);
const href = (o: { page?: number | null; after?: string | null }) => `/l?${o.page ? `page=${o.page}` : ""}${o.after ? `after=${o.after}` : ""}`;
const row = (i: number): LeadRow => ({ key: `l-${i}`, kind: "lead", id: String(i), name: `Lead ${i}`, chip: i % 3 === 0 ? "won" : "new", source: "indiamart", nearby: false, line: "Sarees", at: "2026-12-20T05:00:00Z", hot: false, isNew: false }) as LeadRow;
const ROWS = Array.from({ length: 25 }, (_, i) => row(i + 1));
const props = (over: Partial<LeadsV6Props> = {}): LeadsV6Props => ({
  words: appDict("en") as Record<string, string>,
  lang: "en",
  base: "/app/tenants/t1",
  help: <button type="button">?</button>,
  rows: ROWS,
  counts: { ...chipCounts(ROWS), all: 71 },
  chip: "all",
  q: "",
  sourceNames: {},
  selected: null,
  touches: null,
  chipHref: (c) => `/x?chip=${c}`,
  rowHref: (r) => `/x?open=${r.key}`,
  moreHref: null,
  canAdd: true,
  unavailable: false,
  mock: false,
  ...over,
});

describe("the page numbers and the bar's logic", () => {
  it("first, last, current and neighbours, gaps as …", () => {
    expect(pageNumbers(1, 3)).toEqual([1, 2, 3]);
    expect(pageNumbers(5, 9)).toEqual([1, null, 4, 5, 6, null, 9]);
    expect(pageNumbers(1, 1)).toEqual([1]);
  });
  it("with the API's total: 1 to 25 of 71, three pages, Next; page 3 says 51 to 71", () => {
    const p1 = pagerOf({ total: 71, leadCount: 25, offset: 0, nextCursor: "c", after: null, page: null, href });
    // Next goes by the cursor (offset pages shift when leads come in), with the page number as its label
    expect(p1).toMatchObject({ from: 1, to: 25, total: 71, page: 1, pages: 3, partial: true, nextHref: "/l?page=2after=c", prevHref: null });
    const p3 = pagerOf({ total: 71, leadCount: 21, offset: 50, nextCursor: null, after: null, page: 3, href });
    expect(p3).toMatchObject({ from: 51, to: 71, page: 3, nextHref: null, prevHref: "/l?page=2" });
  });
  it("without a total: Next 25 by the cursor and First page from page 2; one page is not partial", () => {
    expect(pagerOf({ total: null, leadCount: 25, offset: 0, nextCursor: "abc", after: null, page: null, href })).toMatchObject({ total: null, partial: true, nextHref: "/l?page=2after=abc", firstHref: null });
    expect(pagerOf({ total: null, leadCount: 25, offset: 0, nextCursor: null, after: "abc", page: null, href })).toMatchObject({ partial: true, nextHref: null, firstHref: "/l?" });
    expect(pagerOf({ total: 12, leadCount: 12, offset: 0, nextCursor: null, after: null, page: null, href }).partial).toBe(false);
  });
});

describe("the Leads page with more than one page", () => {
  it("All keeps the true number (71); the other chips show none; the bar says 1 to 25 of 71 with page links", () => {
    const pager = pagerOf({ total: 71, leadCount: 25, offset: 0, nextCursor: "c", after: null, page: null, href });
    render(<LeadsV6 {...props({ pager })} />);
    const nav = screen.getByRole("navigation", { name: "Filter by status" });
    expect(within(nav).getAllByRole("link").map((c) => c.textContent)).toEqual(["All71", "New", "Contacted", "Visit booked", "Quote", "Won", "Lost"]);
    const bar = screen.getByRole("navigation", { name: "Pages of leads" });
    expect(bar).toHaveTextContent("1 to 25 of 71");
    expect(within(bar).getByRole("link", { name: "Page 2" })).toHaveAttribute("href", "/l?page=2");
    expect(within(bar).getByRole("link", { name: "Next" })).toHaveAttribute("href", "/l?page=2after=c");
    expect(within(bar).getByText("1")).toHaveAttribute("aria-current", "page");
  });
  it("a chip other than All says it filters this page", () => {
    const pager = pagerOf({ total: 71, leadCount: 25, offset: 0, nextCursor: "c", after: null, page: null, href });
    render(<LeadsV6 {...props({ pager, chip: "won", rows: ROWS.filter((r) => r.chip === "won") })} />);
    expect(screen.getByText("This shows the matching leads on this page. Use the pages below to see the others.")).toBeInTheDocument();
  });
  it("one page only: no bar, the chips keep their numbers", () => {
    const pager = pagerOf({ total: 25, leadCount: 25, offset: 0, nextCursor: null, after: null, page: null, href });
    render(<LeadsV6 {...props({ pager, counts: chipCounts(ROWS) })} />);
    expect(screen.queryByRole("navigation", { name: "Pages of leads" })).toBeNull();
    expect(within(screen.getByRole("navigation", { name: "Filter by status" })).getAllByRole("link")[1].textContent).toMatch(/New\d+/);
  });
});

describe("planner's points on #1790", () => {
  it("past the API's offset limit (page 401) there are no page numbers to jump to, only Next by the cursor", () => {
    const p = pagerOf({ total: 20000, leadCount: 25, offset: 401 * 25, nextCursor: "z", after: "y", page: 402, href });
    expect(p.nextHref).toBe("/l?page=403after=z");
    expect(p.prevHref).toBe("/l?page=401"); // offset 10000 is the last one the API takes
    render(<LeadsV6 {...props({ pager: p })} />);
    const bar = screen.getByRole("navigation", { name: "Pages of leads" });
    expect(within(bar).queryByRole("link", { name: "Page 402" })).toBeNull();
    expect(within(bar).queryByRole("link", { name: "Page 800" })).toBeNull();
  });
});
