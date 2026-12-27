import { ApiAuthError } from "@/lib/api/client";
import { fetchQuotes } from "@/lib/api/quotes";
import { listVisits } from "@/lib/api/visits";
import { readReport } from "@/lib/outreach/source";
import type { OutreachReport } from "@/lib/outreach/types";
import { shiftDay } from "@/components/v2/app/visits/dates";
import { visitFigures, visitsMadeIn } from "@/lib/report/week";
import { calledCount, quoteFigures, sourceResults, type DayRange, type SourceResult, type StageCounts } from "@/lib/reports-v6/results";
import { cameThemselves } from "@/lib/reports-v6/series";
import { outreachScreens } from "@/lib/screens/flag";

/**
 * The reads of the design-system-v6 Reports page, each on its own with the person's own token (a part that fails says "not available yet" for its steps; a rejected session is thrown): the lead report of Lead Desk (enquiries, calls answered, visits
 * booked and what a visit cost, per source), the visits of the range (booked, and those that ended in a purchase = won) and the quotes made in it. SERVER ONLY.
 */
export type ResultsRead = { counts: StageCounts; quotesPaise: number | null; sources: SourceResult[]; costPerVisitPaise: number | null; mock: boolean };

async function settle<T>(run: () => Promise<T>): Promise<T | null> {
  try {
    return await run();
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

/**
 * The enquiries of the report: only people who called, wrote or filled a form (owner, 27 Dec 2026: "Enquiries 79" held 69 customers imported from a list), the same rule as Performance; and how many of them were reached. A report without its sources (an older API)
 * has only its total.
 */
function askedOf(report: OutreachReport): { leads: number; called: number } {
  if (report.bySource.length === 0) return { leads: report.total.leads, called: calledCount(report.total) };
  const rows = report.bySource.filter((r) => cameThemselves(r.source));
  return { leads: rows.reduce((n, r) => n + r.leads, 0), called: rows.reduce((n, r) => n + calledCount(r), 0) };
}

export async function readResultsV6(ctx: { token: string; tenantId: string; userId: string }, range: Pick<DayRange, "from" | "to">): Promise<ResultsRead> {
  const [report, visits, quotes] = await Promise.all([
    outreachScreens() === "off" ? Promise.resolve<OutreachReport | null>(null) : readReport(ctx, range.from, range.to),
    // the visits of the range by their day (the purchases) AND the visits made in the range wherever their day is (the figure "Visits booked", the same meaning as Today's "numbers of the day"): the list is asked wider, by the visit's day
    settle(async () => {
      const wide = (await listVisits(ctx.token, ctx.tenantId, { from: shiftDay(range.from, -30), to: shiftDay(range.to, 90) })).items;
      return { ...visitFigures(wide.filter((v) => v.date >= range.from && v.date <= range.to), range), booked: visitsMadeIn(wide, range) };
    }),
    settle(() => fetchQuotes(ctx.token, ctx.tenantId, 50)),
  ]);
  const q = quotes === null ? null : quoteFigures(quotes, range);
  const asked = report ? askedOf(report) : null;
  const counts: StageCounts = {
    enquiries: asked ? asked.leads : null,
    called: asked ? asked.called : null,
    // the visits the assistant booked from the lead report when the visit list could not be read
    visits: visits ? visits.booked : report ? report.total.bookings : null,
    quotes: q ? q.count : null,
    won: visits ? visits.bought : null,
  };
  return { counts, quotesPaise: q ? q.paise : null, sources: report ? sourceResults(report.bySource) : [], costPerVisitPaise: report ? report.total.costPerBookingPaise : null, mock: outreachScreens() === "mock" };
}
