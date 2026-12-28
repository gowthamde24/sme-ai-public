import { notFound, redirect } from "next/navigation";
import type { ReactNode } from "react";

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
import { rowsOf, STEP_TOOLS } from "@/lib/connectors/unified";
import { developerKeysScreens, jobsScreens } from "@/lib/screens/flag";
import { calendarContent } from "@/app/app/tenants/[tenantId]/calendar-content";
import { stepContent, type StepTool } from "@/app/app/tenants/[tenantId]/step-content";

import { connectorActionsFor } from "@/app/app/tenants/[tenantId]/connectors/connector-bindings";

import * as commerceMoves from "@/components/v2/app/connectors-commerce/commerce-actions";
import { bindActions } from "@/components/v2/app/connectors-commerce/actions";

import { ConnectHelpLinks } from "../help/ConnectHelpLinks";

import { CalendarPanelCard } from "./CalendarPanelCard";
import { ConnectList } from "./ConnectList";
import { LazySourceCards } from "./LazySteps";
import { LazyToolDrawer } from "./LazyToolDrawer";
import { SetUpForMe } from "./SetUpForMe";
import type { SheetFix } from "./SheetNeedsLook";

/**
 * "Connect your tools" (Owner and Admin; CONNECT_V2_SCREENS, docs/contracts/connectors-v2.md): ONE list of the places leads come from, where results go and the calendars, with a status in plain words and one action each. It is what
 * `/lead-sources` shows while the flag is on (the old page stays at `?classic=1`). It reads what the old Sources and Connectors pages read; a part whose own switch is off is not drawn. Anyone else gets "not found".
 */
/** The words the lead-source cards need inside the panel (the same as the old Lead sources page), and those of the step screens. */
const PANEL_CARD_WORDS = ["scc.", "lsrc.", "calling.rules.", "lsg.", "li.consent.", "li.err.", "li.refused.", "li.tag.", "li.cost.", "sc.", "jobs.trust.consent", "lsrc.copy", "lsrc.copied"] as const;
const STEP_WORDS = ["crm.setup.", "crm.fail.", "li.", "al.", "jobs.trust.consent"] as const;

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
  const words = wordsFor(lang, ["cx.", "crm.fail.", "crm.oauth.", "crm.setup.", "gcal.err.", "sg.row.developers", "sg.v.open"]);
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
  // ONE TOOL in place (`?tool=<row>`): its whole job in the side panel: bringing leads in (a step screen or the lead source's own card) and sending results (the connector card). Only a tool the page draws; anything else is simply no panel.
  const rows = rowsOf(loaded.sections);
  const openRow = tool && /^[a-z0-9_]{2,30}$/.test(tool) ? (rows.find((r) => r.id === tool) ?? null) : null;
  const outType = openRow?.chips.find((c) => c.kind === "out" && c.tool.type !== undefined)?.tool.type;
  const outCard = outType ? cardToOpen(outType, loaded.results) : null;
  const inTool = openRow?.chips.find((c) => c.kind === "in" && c.tool.kind !== undefined)?.tool;
  let inSlot: ReactNode = null;
  if (openRow && inTool) {
    const panelBase = `/app/tenants/${tenantId}`;
    // a tool with a step screen shows that screen's body; when the step screen is not open for this workspace (Facebook here), or the lead source has none, its own card is shown
    const step = (STEP_TOOLS as readonly string[]).includes(inTool.id) ? await stepContent({ tenantId, tool: inTool.id as StepTool, token: user.accessToken, role, lang, meta: undefined }) : null;
    const leadCard = loaded.leads?.find((c) => c.kind === inTool.kind);
    if (step) {
      inSlot = (
        <>
          {step.aside.length > 0 ? (
            <div className="mb-3 flex flex-col gap-1">
              {step.aside.map((line) => (
                <p key={line} className="m-0 text-[15px] text-muted">
                  {step.words[line] ?? line}
                </p>
              ))}
            </div>
          ) : null}
          {step.body}
          <div className="mt-4 border-t border-line pt-3">
            <SetUpForMe tool={inTool.id} words={step.words} box={setup} />
          </div>
        </>
      );
    } else if (leadCard) {
      inSlot = <LazySourceCards words={wordsFor(lang, PANEL_CARD_WORDS)} initial={[leadCard]} endpoint={`${panelBase}/lead-sources/cards`} base={panelBase} metaReturn={false} inPanel openCard={inTool.kind} consentTick={jobsScreens() !== "off"} metaConnect="off" />;
    }
  }
  // a calendar's settings (status, Connect, the two switches, Sync now, Disconnect) are its whole job: the same content the calendar's own page shows
  const booking = openRow && openRow.group === "cal" ? loaded.calendars?.items.find((c) => c.kind === openRow.id) : undefined;
  if (booking) inSlot = <CalendarPanelCard calendar={booking} words={wordsFor(lang, ["crm.", "apierr.", "cn."])} actions={bindActions(tenantId, commerceMoves)} />;
  else if (openRow && openRow.group === "cal") {
    try {
      const cal = await calendarContent({ tenantId, token: user.accessToken, role, lang, result: null });
      if (cal) inSlot = cal.body;
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      throw error;
    }
  }
  const showPanel = openRow !== null && (outCard !== null || inSlot !== null);
  const panelWords = showPanel ? wordsFor(lang, ["cx.", "crm.", "apierr.", ...PANEL_CARD_WORDS, ...STEP_WORDS]) : null;
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["cx.title"] ?? ""} sub={words["cx.sub"]} />
      <ConnectHelpLinks lang={lang} base={`/app/tenants/${tenantId}`} />
      <ConnectList words={words} lang={lang} base={`/app/tenants/${tenantId}`} sections={loaded.sections} failed={loaded.failed} start={startCrmSignInAction.bind(null, tenantId)} startCalendar={startCalendarSignInAction.bind(null, tenantId)} setup={setup} sheetFix={sheetFix} developers={developerKeysScreens() !== "off"} />
      {showPanel && openRow && panelWords ? (
        <LazyToolDrawer words={panelWords} title={openRow.chips[0].tool.nameKey ? panelWords[`cx.t.${openRow.chips[0].tool.nameKey}`] ?? "" : (openRow.chips[0].tool.label ?? "")} card={outCard} events={loaded.results?.events ?? []} actions={connectorActionsFor(tenantId)} readOnly={!loaded.results?.available} setup={setup} inSlot={inSlot} closeHref={`/app/tenants/${tenantId}/lead-sources`} />
      ) : null}
    </main>
  );
}
