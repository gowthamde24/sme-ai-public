import { notFound, redirect } from "next/navigation";

import { PageTop, NotShownV2 } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { UsageView } from "@/components/v2/app/usage/UsageView";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { readBalance } from "@/lib/balance/source";
import { earlyAccess, usageInBilling, usageScreens } from "@/lib/screens/flag";

import { readUsed } from "./read";

export const metadata = { title: `Usage · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/usage (USAGE_SCREENS; Owner and Admin): since 23 Dec 2026 a part of Credits and billing, and this address leads there. Only under free early access (no Billing row, nothing charged) it is still a page. The
 * calls and minutes of each team member are shown to a shop that pays for its calls, and to a free shop when the API counted its real calls; with an older API (charged calls only) a free shop is led to its Calls page. `mock` shows invented numbers. A read that fails says so in its place; only a rejected session leaves the page.
 */
export default async function UsageRoute({ params }: PageProps<"/app/tenants/[tenantId]/usage">) {
  const { tenantId } = await params;
  const mode = usageScreens();
  if (!isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  if (usageInBilling()) redirect(`/app/tenants/${tenantId}/billing#usage`); // 23 Dec 2026: a part of Credits and billing; that page says who may see it
  if (mode === "off") notFound();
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
  const balance = mode === "mock" || earlyAccess() ? null : await readBalance(user.accessToken, tenantId).catch(() => null); // (not known = not counted)
  const { ai, people } = await readUsed(user.accessToken, tenantId, mode === "mock", balance !== null && !balance.exempt);
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["us.title"] ?? "Usage"} sub={words["us.sub"]} />
      <UsageView words={words} ai={ai} people={people} lang={lang} callsHref={`/app/tenants/${tenantId}/calls`} />
    </main>
  );
}
