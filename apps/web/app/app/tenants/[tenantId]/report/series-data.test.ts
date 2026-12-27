import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ orders: vi.fn(), visits: vi.fn(), calls: vi.fn(), leads: vi.fn() }));
vi.mock("@/lib/api/calls", () => ({ listCalls: (...a: unknown[]) => h.calls(...a) }));
vi.mock("@/lib/api/lead-desk", () => ({ listLeadArrivals: (...a: unknown[]) => h.leads(...a) }));
vi.mock("@/lib/api/orders", () => ({ fetchOrders: (...a: unknown[]) => h.orders(...a) }));
vi.mock("@/lib/api/visits", () => ({ listVisits: (...a: unknown[]) => h.visits(...a) }));

import { lastDays, periodOf } from "@/lib/reports-v6/period";
import { readSeriesV6 } from "./series-data";

const T = "22222222-2222-4222-8222-222222222222";
beforeEach(() => {
  h.orders.mockReset();
  h.visits.mockReset().mockResolvedValue({ items: [] });
  h.calls.mockReset().mockResolvedValue({ items: [], nextCursor: null });
  h.leads.mockReset().mockResolvedValue({ rows: [], nextCursor: null });
});

describe("sales from visits (the orders of the visits that bought)", () => {
  it("reads orders in pages of at most 50 (the API refuses more) and counts the sales", async () => {
    const period = periodOf({}, Date.parse("2026-11-14T10:00:00Z"));
    const day = period.days[3];
    h.visits.mockResolvedValue({ items: [{ id: "v1", date: day, status: "done", outcome: "bought", order_id: "o1" }] });
    h.orders.mockImplementation(async (_t: string, _id: string, o: { limit: number }) => {
      if (o.limit > 50) throw new Error("422");
      return { items: [{ id: "o1", order_total_paise: 1250000 }], next_cursor: null };
    });
    const out = await readSeriesV6({ token: "tok", tenantId: T }, period);
    expect(h.orders).toHaveBeenCalledWith("tok", T, expect.objectContaining({ limit: 50 }));
    expect(out.sales).toMatchObject({ total: 1250000, missing: 0 });
  });
});

describe("the visits of a long period", () => {
  it("are read in stretches the API takes (at most 62 days each), every day once", async () => {
    h.visits.mockResolvedValue({ items: [] });
    const period = lastDays(90, Date.parse("2026-11-14T10:00:00Z"));
    await readSeriesV6({ token: "tok", tenantId: T }, period);
    const asked = h.visits.mock.calls.map((c) => c[2] as { from: string; to: string }).sort((a, b) => a.from.localeCompare(b.from));
    expect(asked.length).toBeGreaterThan(1);
    const span = (r: { from: string; to: string }) => (Date.parse(r.to) - Date.parse(r.from)) / 86_400_000 + 1;
    expect(asked.every((r) => span(r) <= 62)).toBe(true);
    expect(asked.reduce((n, r) => n + span(r), 0)).toBe(180);
    expect([asked[0].from, asked[asked.length - 1].to]).toEqual([period.previous.from, period.to]);
  });
  it("a full answer (300) is read again in halves, so no visit is lost", async () => {
    const period = lastDays(7, Date.parse("2026-11-14T10:00:00Z"));
    const visit = { id: "v", date: period.days[6], status: "booked", outcome: null, order_id: null };
    h.visits.mockImplementation(async (_t: string, _id: string, o: { from: string; to: string }) => ({ items: o.from === period.previous.from && o.to === period.to ? Array(300).fill(visit) : o.to === period.to ? Array(200).fill(visit) : [] }));
    expect((await readSeriesV6({ token: "tok", tenantId: T }, period)).visits?.total).toBe(200);
  });
});

const NOW = Date.parse("2026-11-14T10:00:00Z");
const CTX = { token: "tok", tenantId: T };
describe("busiest times", () => {
  const call = (createdAt: string, over: object = {}) => ({ createdAt, direction: "inbound", costPaise: null, sandbox: false, simulated: false, testCall: false, ...over });
  it("are the incoming calls of the chosen days, without test calls unless the page shows them", async () => {
    const items = [call("2026-11-13T06:00:00Z"), call("2026-11-13T06:10:00Z", { sandbox: true }), call("2026-11-13T06:20:00Z", { simulated: true }), call("2026-11-13T06:30:00Z", { testCall: true }), call("2026-10-01T06:00:00Z")];
    h.calls.mockResolvedValue({ items, nextCursor: null });
    expect((await readSeriesV6(CTX, lastDays(7, NOW))).heat?.total).toBe(1);
    expect((await readSeriesV6(CTX, lastDays(7, NOW), true)).heat?.total).toBe(4);
    expect((await readSeriesV6(CTX, lastDays(90, NOW))).heat?.total).toBe(2);
  });
});

describe("people who asked", () => {
  it("leaves out the lists the shop added and the people it typed in by hand (owner, 27 Dec 2026: only people who called, wrote or filled a form); a source nobody named stays", async () => {
    const rows = ["excel_upload", "google_sheet", "pasted_list", "vcard", "lead_finder", "justdial", "manual", null].map((source) => ({ createdAt: "2026-11-13T06:00:00Z", source }));
    h.leads.mockResolvedValue({ rows, nextCursor: null });
    expect((await readSeriesV6(CTX, lastDays(7, NOW))).enquiries).toMatchObject({ total: 2 });
  });
  it("tells a list cut inside the chosen days from one cut in the days before", async () => {
    h.leads.mockResolvedValue({ rows: [{ createdAt: "2026-11-13T06:00:00Z", source: null }], nextCursor: "more" });
    expect(await readSeriesV6(CTX, lastDays(7, NOW))).toMatchObject({ capped: true, beforeCut: true });
    h.leads.mockResolvedValue({ rows: [{ createdAt: "2026-11-04T06:00:00Z", source: null }], nextCursor: "more" });
    expect(await readSeriesV6(CTX, lastDays(7, NOW))).toMatchObject({ capped: false, beforeCut: true });
  });
});

describe("sales with more orders than are read", () => {
  it("counts what is missing in the days before, so they are not compared", async () => {
    const period = lastDays(7, NOW);
    h.visits.mockResolvedValue({ items: [{ id: "a", date: period.days[3], status: "done", outcome: "bought", order_id: "new" }, { id: "b", date: period.previous.from, status: "done", outcome: "bought", order_id: "old" }] });
    h.orders.mockResolvedValue({ items: [{ id: "new", order_total_paise: 100 }], next_cursor: "more" });
    expect((await readSeriesV6(CTX, period)).sales).toMatchObject({ total: 100, missing: 0, missingBefore: 1 });
  });
});
