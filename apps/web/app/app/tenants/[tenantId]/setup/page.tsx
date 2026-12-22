import { notFound, redirect } from "next/navigation";

import { GuidedSetup } from "@/components/v2/app/setup/GuidedSetup";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";

import { setupActionsFor } from "../setup-bind";
import { readSetupFacts } from "../setup-data";
import { setupWords } from "../setup-words";

export const metadata = { title: `Set up · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/setup (guided setup v1, owner 22 Dec 2026): ONE place where a first-time shop owner answers one plain question at a time (name and town, address, open days and hours, what they sell
 * and its prices, what the assistant must never promise, one test question), each saved through the API its own screen already uses, each skippable. The same wizard as the first-run setup on Today, for every
 * business type and every look of Today. Owner and Admin only (the address question is the Owner's); anyone else goes back to Today.
 */
export default async function SetupRoute({ params }: PageProps<"/app/tenants/[tenantId]/setup">) {
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  const base = `/app/tenants/${tenantId}`;
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    notFound();
  }
  if (tenant.role !== "owner" && tenant.role !== "admin") redirect(base);
  const lang = await getLang();
  let facts;
  try {
    facts = await readSetupFacts(user.accessToken, tenantId, tenant.name, { role: tenant.role, lang });
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    throw error;
  }
  return (
    <main className={pageMain} lang={lang}>
      <GuidedSetup tenantId={tenantId} base={base} lang={lang} facts={facts} words={setupWords(lang)} actions={setupActionsFor(tenantId)} />
    </main>
  );
}
