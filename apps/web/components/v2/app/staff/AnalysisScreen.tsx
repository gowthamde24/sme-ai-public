import { redirect } from "next/navigation";

import { FunnelView, HealthView, PeriodChips, SignupsView, SupportNumbersView, UsageView } from "@/components/v2/app/staff/Analysis";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { periodOf } from "@/lib/staff/analysis";
import { ANALYSIS_ROLES, type AnalysisKind, analysisSource } from "@/lib/staff/analysis-source";
import { ANALYSIS } from "@/lib/staff/analysis-words";
import { loadStaff } from "@/lib/staff/load";
import type { Result } from "@/lib/staff/source";
import { TEXT } from "@/lib/staff/words";

/** Where each analysis page lives (the menu and the period chips use the same addresses). */
export const ANALYSIS_HREF: Record<AnalysisKind, string> = { signups: "/staff/signups", funnel: "/staff/funnel", usage: "/staff/usage", health: "/staff/health", support: "/staff/support-numbers" };

/**
 * One analysis page (work order item 3): the frame's checks, the role (the API decides again), the period (`?period=7d|30d|90d`, India dates), one read, and plain words for every refusal. A 404 from the API means the switch
 * ADMIN_ANALYSIS is off on that server: "Not switched on yet", never an error. SERVER ONLY.
 */
export async function AnalysisScreen({ kind, query }: { kind: AnalysisKind; query: Record<string, string | string[] | undefined> }) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  const role = overview.role;
  const title = ANALYSIS.titles[kind];
  if (!ANALYSIS_ROLES[kind].includes(role)) return <InlineScreen title={ANALYSIS.notRoleTitle} body={ANALYSIS.notRoleBody} keep={keep} />;
  const period = periodOf(query.period, new Date());
  const source = await analysisSource(role);
  const chips = kind === "health" ? null : <PeriodChips base={ANALYSIS_HREF[kind]} period={period} keep={keep} />;
  const refused = (got: Result<unknown> & { ok: false }) => {
    if (got.failure === "signed_out") redirect("/staff/signed-out");
    if (got.failure === "not_found") return <InlineScreen title={ANALYSIS.notOnTitle} body={ANALYSIS.notOnBody} keep={keep} />;
    if (got.failure === "no_access") return <InlineScreen title={ANALYSIS.notRoleTitle} body={ANALYSIS.notRoleBody} keep={keep} />;
    // the server answered but one part was not in the form this page reads: say which, with the reference in the log (13 Dec 2026: the generic sentence hid a field mismatch)
    if (got.part) return <InlineScreen title={ANALYSIS.unreadTitle(title)} body={ANALYSIS.unreadBody(got.part, got.ref ?? "")} keep={keep} />;
    return <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />;
  };
  const frame = (body: React.ReactNode) => (
    <>
      <Topbar title={title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      {chips}
      {body}
    </>
  );
  switch (kind) {
    case "signups": {
      const got = await source.signups(period);
      if (!got.ok) return refused(got);
      // the CSV carries names: the owner only (a viewer's answer has none)
      const csv = role === "owner" ? `/staff/signups/csv?period=${period.key}${keep ? `&${keep.replace(/^\?/, "")}` : ""}` : null;
      return frame(<SignupsView data={got.data} csvHref={csv} rows={role !== "viewer"} />);
    }
    case "funnel": {
      const got = await source.funnel(period);
      return got.ok ? frame(<FunnelView data={got.data} />) : refused(got);
    }
    case "usage": {
      const got = await source.usage(period);
      return got.ok ? frame(<UsageView data={got.data} totalsOnly={false} />) : refused(got);
    }
    case "health": {
      const got = await source.health();
      return got.ok ? frame(<HealthView data={got.data} keep={keep} canOpen={role === "owner" || role === "support"} />) : refused(got);
    }
    case "support": {
      const got = await source.supportNumbers(period);
      return got.ok ? frame(<SupportNumbersView data={got.data} />) : refused(got);
    }
  }
}
