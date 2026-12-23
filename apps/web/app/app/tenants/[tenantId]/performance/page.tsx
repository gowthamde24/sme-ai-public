import { notFound, redirect } from "next/navigation";

import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { PerformanceView } from "@/components/v2/app/performance/PerformanceView";
import { ApiDownV2, NotShownV2 } from "@/components/v2/app/parts";
import { PackReportsList } from "@/components/v2/app/reports/PackReports";
import { BRAND_NAME } from "@/design/brand";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { getPerformance, PERFORMANCE_DAYS, type PerformanceDays } from "@/lib/api/performance";
import { getReportCatalogue } from "@/lib/api/reports";
import { requireUser } from "@/lib/auth/session";
import { clock } from "@/lib/clock";
import { sourceNames } from "@/lib/outreach/words";
import { lastDays } from "@/lib/reports-v6/period";

import { packReportWords } from "../report/pack-report-words";
import { readMore } from "./more-data";

export const metadata = { title: `Performance · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const pick = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

/**
 * /app/tenants/[tenantId]/performance: THE Performance page (owner, 23 Dec 2026: the old /report page is part of it and its address leads here). `?days=7|30|90` (30 is the default) and `?test=1` (test calls are left out unless asked).
 * The calls come from C1's docs/contracts/insights.md section 2 (Owner, Admin, Sales; a Viewer is told it is not shown to the role). The visits, the sales and the rest are the Owner's and the Admins', as they were on /report.
 * A read that fails leaves its own part out or says so in plain words; nothing is filled in.
 */
export default async function PerformancePage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/performance">) {
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  const sp = await searchParams;
  const asked = Number(pick(sp.days));
  const days: PerformanceDays = (PERFORMANCE_DAYS as readonly number[]).includes(asked) ? (asked as PerformanceDays) : 30;
  const test = pick(sp.test) === "1";
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  const lang = await getLang();
  const words = wordsFor(lang, ["perf.", "rv6.", "ld.source."]);
  if (tenant.role === "viewer") return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={words["perf.title"] ?? "Performance"} message={words["perf.noview"] ?? ""} />;
  const admin = tenant.role === "owner" || tenant.role === "admin";
  const token = user.accessToken;
  const base = `/app/tenants/${tenantId}`;
  const now = clock();
  // (a 404 of an older API, or anything else but a rejected session: that part is not there)
  const settle = <T,>(run: Promise<T>): Promise<T | null> =>
    run.catch((error: unknown) => {
      if (error instanceof ApiAuthError) redirect("/login");
      return null;
    });
  const [data, more, catalogue] = await Promise.all([
    settle(getPerformance(token, tenantId, days, test)),
    admin ? settle(readMore({ token, tenantId, userId: user.id }, lastDays(days, now), test)) : null,
    admin ? settle(getReportCatalogue(token, tenantId)) : null,
  ]);
  const entries = (catalogue?.items ?? []).filter((i) => i.code !== "weekly.summary").map((i) => ({ code: i.code, window: i.window }));
  return (
    <PerformanceView
      words={words}
      lang={lang}
      base={base}
      businessName={tenant.name}
      help={helpTipFor(lang, base, "reports", true)}
      data={data}
      more={more}
      full={admin}
      period={lastDays(days, now)}
      sourceNames={sourceNames(words)}
      days={days}
      test={test}
      packReports={entries.length > 0 ? <PackReportsList base={base} entries={entries} words={packReportWords(lang)} /> : null}
    />
  );
}
