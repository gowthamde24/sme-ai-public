import { notFound, redirect } from "next/navigation";

import { PageTop, NotShownV2 } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { UsageView } from "@/components/v2/app/usage/UsageView";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { getAiUsage, type AiUsage } from "@/lib/api/ai-usage";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { getUsageByEmployee, type UsageByEmployee } from "@/lib/api/usage-by-employee";
import { requireUser } from "@/lib/auth/session";
import { usageScreens } from "@/lib/screens/flag";

export const metadata = { title: `Usage · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const SAMPLE_AI: AiUsage = { today_percent: 42, month_percent: 18, resets_at_today: "2026-12-05T18:30:00Z", resets_at_month: "2027-01-01T18:30:00Z", state: "ok" };

/**
 * /app/tenants/[tenantId]/usage (USAGE_SCREENS; Owner and Admin): what the AI has used today and this month and the calls and minutes of each team member in the last 30 days, in plain words and without any money, so it also works
 * under free early access. `mock` shows invented numbers. A read that fails says so in its place; only a rejected session leaves the page.
 */
export default async function UsageRoute({ params }: PageProps<"/app/tenants/[tenantId]/usage">) {
  const { tenantId } = await params;
  const mode = usageScreens();
  if (mode === "off" || !isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    notFound();
  }
  const lang = await getLang();
  const words = wordsFor(lang, ["us.", "int.admins_only"]);
  if (tenant.role !== "owner" && tenant.role !== "admin") return <NotShownV2 tenantId={tenantId} tenantName={tenant.name} title={words["us.title"] ?? "Usage"} message={words["int.admins_only"] ?? ""} />;
  let ai: AiUsage | null = null;
  let people: UsageByEmployee | null = null;
  if (mode === "mock") {
    ai = SAMPLE_AI;
    people = { days: 30, totalSpentPaise: 0, totalSpentText: "", employees: [{ employeeId: "e1", name: "Reception", role: "assistant", isDefault: true, status: "active", spentPaise: 0, spentText: "", calls: 58, minutes: 144.4, avgPaisePerCall: null, avgPerCallText: null, share: null }, { employeeId: "e2", name: "Lead follow-up", role: "follow_up", isDefault: false, status: "active", spentPaise: 0, spentText: "", calls: 21, minutes: 36.2, avgPaisePerCall: null, avgPerCallText: null, share: null }], searches: { spentPaise: 0, spentText: "", searches: 0, share: null }, balancePaise: 0, balanceText: "", dailySpendPaise: null, runwayDays: null, runwayText: null, spent24hPaise: 0, spent24hText: "", calls30d: 79, lastTopUp: null } as unknown as UsageByEmployee;
  } else {
    const soft = async <T,>(run: () => Promise<T>): Promise<T | null> => {
      try {
        return await run();
      } catch (error) {
        if (error instanceof ApiAuthError) redirect("/login");
        escalate(error);
        return null;
      }
    };
    [ai, people] = await Promise.all([soft(() => getAiUsage(user.accessToken, tenantId)), soft(() => getUsageByEmployee(user.accessToken, tenantId, 30))]);
  }
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["us.title"] ?? "Usage"} sub={words["us.sub"]} />
      <UsageView words={words} ai={ai} people={people} lang={lang} />
    </main>
  );
}
