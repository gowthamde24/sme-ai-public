import { notFound, redirect } from "next/navigation";

import { PerformanceView } from "@/components/v2/app/performance/PerformanceView";
import { ApiDownV2, NotShownV2 } from "@/components/v2/app/parts";
import { BRAND_NAME } from "@/design/brand";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { getPerformance, PERFORMANCE_DAYS, type Performance, type PerformanceDays } from "@/lib/api/performance";
import { requireUser } from "@/lib/auth/session";

export const metadata = { title: `Performance · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const pick = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

/**
 * /app/tenants/[tenantId]/performance (IA step 2; C1's docs/contracts/insights.md section 2): how the calls went, for the Owner, Admin and Sales (a Viewer is told it is not shown to the role). `?days=7|30|90` (30 is the default) and `?test=1` (test calls are left out unless asked).
 * An API without the route (404) or one that cannot be read says so in plain words; nothing is filled in.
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
  const words = wordsFor(lang, ["perf."]);
  if (tenant.role === "viewer") return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={words["perf.title"] ?? "Performance"} message={words["perf.noview"] ?? ""} />;
  let data: Performance | null = null;
  try {
    data = await getPerformance(user.accessToken, tenantId, days, test);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    // a 404 (the API does not have it yet) or anything else: the page says it is not available, it never fills in
  }
  return <PerformanceView words={words} lang={lang} base={`/app/tenants/${tenantId}`} data={data} days={days} test={test} />;
}
