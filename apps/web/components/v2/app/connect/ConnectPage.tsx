import { notFound, redirect } from "next/navigation";

import { PageTop } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { requireUser } from "@/lib/auth/session";
import { resumeSheetAction, startCalendarSignInAction, startCrmSignInAction } from "@/app/app/tenants/[tenantId]/connect-oauth-actions";
import { sendSetupRequestAction } from "@/app/app/tenants/[tenantId]/support-request-actions";
import { listSheetLinks } from "@/lib/api/lead-imports";
import { getShareAddress } from "@/lib/api/sheet-share";
import { readSetupState } from "@/lib/api/support-requests";
import { loadSections } from "@/lib/connectors/load";
import { cardToOpen } from "@/lib/connectors/open-tool";

import { connectorActionsFor } from "@/app/app/tenants/[tenantId]/connectors/connector-bindings";

import { ConnectList } from "./ConnectList";
import { LazyToolDrawer } from "./LazyToolDrawer";
import type { SheetFix } from "./SheetNeedsLook";

/**
 * "Connect your tools" (Owner and Admin; CONNECT_V2_SCREENS, docs/contracts/connectors-v2.md): ONE list of the places leads come from, where results go and the calendars, with a status in plain words and one action each. It is what
 * `/lead-sources` shows while the flag is on (the old page stays at `?classic=1`). It reads what the old Sources and Connectors pages read; a part whose own switch is off is not drawn. Anyone else gets "not found".
 */
export async function ConnectPage({ tenantId, tool }: { tenantId: string; /** `?tool=<type>`: that tool's card is open in the side panel over the list */ tool?: string }) {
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
  // "Have us set it up" stores a request when the API has the route (its own switch); otherwise the plain support chat link
  const requests = await readSetupState(user.accessToken, tenantId);
  const setup = requests ? { send: sendSetupRequestAction.bind(null, tenantId), byTool: requests } : null;
  // a linked Google Sheet that needs a look: its panel with "Check again" (best effort: a part that cannot be read leaves the panel out; the row still shows the state)
  let sheetFix: SheetFix | null = null;
  if (loaded.sections.some((s) => s.tools.some((x) => x.id === "sheet" && x.state === "needs_attention"))) {
    try {
      const link = (await listSheetLinks(user.accessToken, tenantId)).find((l) => l.status !== "active");
      if (link) {
        const share = await getShareAddress(user.accessToken, tenantId).catch(() => ({ available: false, address: null }));
        sheetFix = { linkId: link.id, lastError: link.last_error, address: share.address, resume: resumeSheetAction.bind(null, tenantId) };
      }
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
    }
  }
  // ONE tool's card in place (`?tool=hubspot`): only a tool whose card the API gave; anything else is simply no panel
  const open = cardToOpen(tool, loaded.results);
  const panelWords = open ? wordsFor(lang, ["cx.drawer.", "crm.", "apierr."]) : null;
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["cx.title"] ?? ""} sub={words["cx.sub"]} />
      <ConnectList words={words} lang={lang} base={`/app/tenants/${tenantId}`} sections={loaded.sections} failed={loaded.failed} start={startCrmSignInAction.bind(null, tenantId)} startCalendar={startCalendarSignInAction.bind(null, tenantId)} setup={setup} sheetFix={sheetFix} />
      {open && panelWords && loaded.results ? (
        <LazyToolDrawer words={panelWords} card={open} events={loaded.results.events} actions={connectorActionsFor(tenantId)} readOnly={!loaded.results.available} setup={setup} closeHref={`/app/tenants/${tenantId}/lead-sources`} />
      ) : null}
    </main>
  );
}
