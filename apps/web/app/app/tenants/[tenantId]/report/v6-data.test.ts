import { beforeEach, describe, expect, it, vi } from "vitest";

const readReport = vi.fn();
vi.mock("@/lib/outreach/source", () => ({ readReport: (...a: unknown[]) => readReport(...a) }));
vi.mock("@/lib/api/visits", () => ({ listVisits: async () => ({ items: [] }) }));
vi.mock("@/lib/api/quotes", () => ({ fetchQuotes: async () => [] }));
vi.mock("@/lib/screens/flag", () => ({ outreachScreens: () => "live" }));

import { readResultsV6 } from "./v6-data";

const row = (source: string, leads: number, calls = 0) => ({ source, leads, calls, connectedRate: 100, firstTouchMedianSeconds: null, interestedPct: 0, bookings: 0, callCostPaise: 0, leadCostPaise: 0, costPerBookingPaise: null });
const read = () => readResultsV6({ token: "t", tenantId: "x", userId: "u" }, { from: "2026-12-21", to: "2026-12-27" });
beforeEach(() => vi.clearAllMocks());

describe("This week's results: enquiries (owner, 27 Dec 2026: 79 held 69 imported customers)", () => {
  it("only people who called, wrote or filled a form", async () => {
    readReport.mockResolvedValue({ bySource: [row("excel_upload", 60, 30), row("pasted_list", 9), row("manual", 2), row("phone_call", 6, 4), row("website_form", 4, 1)], total: row("", 81, 35) });
    expect((await read()).counts).toMatchObject({ enquiries: 10, called: 5 });
  });
  it("only imported people = no enquiries; a report without its sources keeps its total", async () => {
    readReport.mockResolvedValue({ bySource: [row("excel_upload", 60)], total: row("", 60) });
    expect((await read()).counts.enquiries).toBe(0);
    readReport.mockResolvedValue({ bySource: [], total: row("", 7, 3) });
    expect((await read()).counts).toMatchObject({ enquiries: 7, called: 3 });
  });
});
