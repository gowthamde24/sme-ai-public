"use server";

import { connectCalendarAction } from "./integrations/google-calendar/actions";
import { sheetLinkAction } from "./import-actions";
import { startOauthAction } from "./connectors/connectors-actions";

/**
 * The ONE button of a row that is connected by signing in at the other tool (Zoho, Salesforce, Google Calendar): asks for the address of that tool's own sign-in page, which the row sends the browser to. One closed answer for the three:
 * `{ok, url}` or `{ok: false, error}` where `error` says which family's sentence to show (`crm:<word>` = crm.fail.*, `gcal:<word>` = gcal.err.*). The role, the flags and the second factor are each family's own (their actions decide).
 */
export type StartAnswer = { ok: true; url: string } | { ok: false; error: string };
export async function startToolAction(tenantId: string, tool: string, variant?: string): Promise<StartAnswer> {
  if (tool === "google_calendar") {
    const r = await connectCalendarAction(tenantId);
    if (r.ok) return r.url ? { ok: true, url: r.url } : { ok: false, error: "gcal:down" };
    return { ok: false, error: `gcal:${r.error}` };
  }
  const r = await startOauthAction(tenantId, tool, variant);
  return r.ok ? { ok: true, url: r.url } : { ok: false, error: `crm:${r.error}` };
}

/** "Check again" under a linked Google Sheet that needs a look: the link's own `resume` (reads the sheet now). One closed answer; the role and the flags are the import actions' own. */
export async function resumeSheetAction(tenantId: string, linkId: string): Promise<{ ok: true } | { ok: false; error: string }> {
  const r = await sheetLinkAction(tenantId, linkId, "resume");
  return r.ok ? { ok: true } : { ok: false, error: String(r.error) };
}
