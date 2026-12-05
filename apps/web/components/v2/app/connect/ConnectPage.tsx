import { notFound, redirect } from "next/navigation";

import { PageTop } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { requireUser } from "@/lib/auth/session";
import { startToolAction } from "@/app/app/tenants/[tenantId]/connect-oauth-actions";
import { loadSections } from "@/lib/connectors/load";

import { ConnectList } from "./ConnectList";

/**
 * "Connect your tools" (Owner and Admin; CONNECT_V2_SCREENS, docs/contracts/connectors-v2.md): ONE list of the places leads come from, where results go and the calendars, with a status in plain words and one action each. It is what
 * `/lead-sources` shows while the flag is on (the old page stays at `?classic=1`). It reads what the old Sources and Connectors pages read; a part whose own switch is off is not drawn. Anyone else gets "not found".
 */
export async function ConnectPage({ tenantId }: { tenantId: string }) {
  if (!isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  let role: string;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    notFound();
  }
  if (role !== "owner" && role !== "admin") notFound();
  const lang = await getLang();
  const words = wordsFor(lang, ["cx.", "crm.fail.", "crm.oauth.", "crm.setup.", "gcal.err."]);
  let loaded;
  try {
    loaded = await loadSections(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["cx.title"] ?? ""} sub={words["cx.sub"]} />
      <ConnectList words={words} lang={lang} base={`/app/tenants/${tenantId}`} sections={loaded.sections} failed={loaded.failed} start={startToolAction.bind(null, tenantId)} />
    </main>
  );
}
