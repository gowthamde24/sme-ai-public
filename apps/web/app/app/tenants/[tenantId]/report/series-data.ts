import { shiftDay } from "@/components/v2/app/visits/dates";
import { ApiAuthError } from "@/lib/api/client";
import { listCalls } from "@/lib/api/calls";
import { listLeadArrivals } from "@/lib/api/lead-desk";
import { fetchOrders } from "@/lib/api/orders";
import { listVisits } from "@/lib/api/visits";
import type { Period } from "@/lib/reports-v6/period";
import { callCost, enquiryFigures, heatmap, indiaDay, salesFigures, visitFigures } from "@/lib/reports-v6/series";

/**
 * The day-by-day reads of the design-system-v6 Reports page, each on its own with the person's own token (a part that cannot be read is null and the page says "not available yet" for it; a rejected session is thrown). Nothing is made up:
 * - enquiries: the leads that arrived (their arrival time and source), newest first, as many pages as the period and the period before it need (at most 6 pages of 100);
 * - visits: the visits of both periods; sales from visits: the orders of the visits that ended in a purchase (at most 6 pages of 50 orders);
 * - what the assistant cost: the `cost_paise` the API gives on each call (what the customer pays), over the calls it lists (at most 4 pages of 50);
 * - busiest times: the incoming calls of the period among those, by weekday and hour; test calls only when the page shows them.
 * SERVER ONLY.
 */
export type SeriesRead = {
  enquiries: ReturnType<typeof enquiryFigures> | null;
  visits: ReturnType<typeof visitFigures> | null;
  sales: ReturnType<typeof salesFigures> | null;
  /** what the calls of the period cost the customer, in paise; null when the API gave no cost */
  callCostPaise: number | null;
  heat: ReturnType<typeof heatmap> | null;
  /** the calls stopped at their page limit inside the period: the busiest times are from its newest part */
  heatCut: boolean;
  /** the leads stopped at their page limit inside the period: the numbers are for its newest part */
  capped: boolean;
  /** ... or in the period before it: no comparison */
  beforeCut: boolean;
};

async function settle<T>(run: () => Promise<T>): Promise<T | null> {
  try {
    return await run();
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

async function leadsSince(token: string, tenantId: string, from: string): Promise<{ rows: { createdAt: string; source: string | null }[]; capped: boolean }> {
  const rows: { createdAt: string; source: string | null }[] = [];
  let cursor: string | null = null;
  for (let page = 0; page < 6; page++) {
    const got = await listLeadArrivals(token, tenantId, cursor);
    rows.push(...got.rows);
    cursor = got.nextCursor;
    const oldest = got.rows.length ? indiaDay(got.rows[got.rows.length - 1].createdAt) : "";
    if (!cursor || got.rows.length === 0 || (oldest !== "" && oldest < from)) return { rows, capped: false };
  }
  return { rows, capped: true };
}

/** The visits API gives at most 62 days and 300 visits in one answer: a longer stretch, or a full answer, is read in two halves. */
const VISIT_DAYS = 62;
const VISIT_ROWS = 300;
async function visitsBetween(token: string, tenantId: string, from: string, to: string): Promise<Awaited<ReturnType<typeof listVisits>>["items"]> {
  const span = Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000) + 1;
  if (span <= VISIT_DAYS) {
    const { items } = await listVisits(token, tenantId, { from, to });
    if (items.length < VISIT_ROWS || span < 2) return items;
  }
  const middle = shiftDay(from, Math.floor(span / 2) - 1);
  const [a, b] = await Promise.all([visitsBetween(token, tenantId, from, middle), visitsBetween(token, tenantId, shiftDay(middle, 1), to)]);
  return [...a, ...b];
}

export async function readSeriesV6(ctx: { token: string; tenantId: string }, period: Period, test = false): Promise<SeriesRead> {
  const { token, tenantId } = ctx;
  const [leads, visits, calls] = await Promise.all([
    settle(() => leadsSince(token, tenantId, period.previous.from)),
    settle(() => visitsBetween(token, tenantId, period.previous.from, period.to)),
    settle(async () => {
      const out: Awaited<ReturnType<typeof listCalls>>["items"] = [];
      let cursor: string | null = null;
      for (let page = 0; page < 4; page++) {
        const got = await listCalls(token, tenantId, cursor);
        out.push(...got.items);
        cursor = got.nextCursor;
        const oldest = got.items.length ? indiaDay(got.items[got.items.length - 1].createdAt) : "";
        if (!cursor || got.items.length === 0 || (oldest !== "" && oldest < period.from)) return { items: out, cut: false };
      }
      return { items: out, cut: true };
    }),
  ]);
  const visitFig = visits ? visitFigures(visits, period) : null;
  // the orders of the visits that bought (their ids come from the visits)
  let sales: SeriesRead["sales"] = null;
  if (visits) {
    const want = new Set(visits.filter((v) => v.outcome === "bought" && v.order_id).map((v) => v.order_id as string));
    const paise = new Map<string, number>();
    if (want.size > 0) {
      await settle(async () => {
        let cursor: string | null = null;
        for (let page = 0; page < 6 && paise.size < want.size; page++) {
          const got = await fetchOrders(token, tenantId, { limit: 50, cursor }); // (the API's own most is 50 a page: 100 was refused, so every sale read "could not be counted yet")
          for (const o of got.items) if (want.has(o.id)) paise.set(o.id, o.order_total_paise);
          cursor = got.next_cursor;
          if (!cursor) break;
        }
      });
    }
    sales = salesFigures(visits, paise, period);
  }
  const heatCalls = calls?.items.filter((c) => (test || !(c.sandbox || c.simulated || c.testCall)) && indiaDay(c.createdAt) >= period.from && indiaDay(c.createdAt) <= period.to) ?? null;
  const oldestLead = leads?.rows.length ? indiaDay(leads.rows[leads.rows.length - 1].createdAt) : "";
  return {
    enquiries: leads ? enquiryFigures(leads.rows, period) : null,
    visits: visitFig,
    sales,
    callCostPaise: calls ? callCost(calls.items, period) : null,
    heat: heatCalls ? heatmap(heatCalls) : null,
    heatCut: calls?.cut ?? false,
    capped: (leads?.capped ?? false) && oldestLead >= period.from,
    beforeCut: leads?.capped ?? false,
  };
}
