import { ApiAuthError } from "@/lib/api/client";
import { fetchQuotes } from "@/lib/api/quotes";
import { readReport } from "@/lib/outreach/source";
import type { Period } from "@/lib/reports-v6/period";
import { indiaDay } from "@/lib/reports-v6/series";
import { quoteFigures, sourceResults, type SourceResult } from "@/lib/reports-v6/results";
import { outreachScreens } from "@/lib/screens/flag";

import { readSeriesV6, type SeriesRead } from "../report/series-data";

/** The most quotes one read of the API gives. */
const QUOTES_READ = 50;

/** What the Performance page shows the Owner and the Admins beside the calls: the visits and their sales, the leads by day and source, what a visit cost, the quotes. A part that cannot be read is null (or an empty list) and is not drawn. */
export type MoreRead = { series: SeriesRead; sources: SourceResult[]; quotes: number | null; mock: boolean };

/** Each read is its own, with the person's own token; a rejected session is thrown. SERVER ONLY. */
export async function readMore(ctx: { token: string; tenantId: string; userId: string }, period: Period, test: boolean): Promise<MoreRead> {
  const mode = outreachScreens();
  const [series, report, quotes] = await Promise.all([
    readSeriesV6(ctx, period, test),
    mode === "off" ? Promise.resolve(null) : readReport(ctx, period.from, period.to),
    fetchQuotes(ctx.token, ctx.tenantId, QUOTES_READ).catch((error: unknown) => {
      if (error instanceof ApiAuthError) throw error;
      return null;
    }),
  ]);
  // a full page of quotes that all fall in the period may leave older ones out: no number is better than one that is too small
  const cut = quotes !== null && quotes.length >= QUOTES_READ && quotes.every((q) => indiaDay(q.created_at) >= period.from);
  return { series, sources: report ? sourceResults(report.bySource) : [], quotes: quotes === null || cut ? null : quoteFigures(quotes, period).count, mock: mode === "mock" };
}
