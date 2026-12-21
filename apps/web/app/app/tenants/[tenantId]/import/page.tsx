import { escalate } from "@/lib/api/failure";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { LazyAddLeads } from "@/components/v2/app/lead-desk/LazyAddLeads";
import { ReloadButton } from "@/components/v2/app/lead-desk/ReloadButton";
import { PageTop } from "@/components/v2/app/parts";
import { alertBox, btnQuiet, mutedText, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { doorBox } from "@/components/v2/app/door/DoorSlot";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError } from "@/lib/api/client";
import { importMode, recentImports, sheetState } from "@/lib/lead-desk/imports/source";
import { startOf } from "@/lib/lead-desk/imports/start";
import { AddLeadsChooser } from "@/components/v2/app/lead-desk/AddLeadsChooser";
import { readVisitSettings } from "@/lib/api/visit-lists";
import { jobsScreens, taskScreens } from "@/lib/screens/flag";

import { createSheetLinkAction, importLeadsAction, previewLeadsAction, readLeadsAction, sheetLinkAction, sheetLinksAction } from "../import-actions";
import { leadDeskContext } from "../lead-desk-prelude";

export const metadata = { title: `Add leads from a list · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/import (night 4, Lead Desk, item 3; a tab of Customers): bring in a list of leads from an Excel or CSV file, a Google Sheet, a pasted list or a contacts file, check the columns, confirm consent and
 * see what will happen before anything is added. Owner, Admin and Sales (a Sales member cannot confirm consent, so nothing is sent to their leads); a Viewer gets "not found". Behind LEADS_SCREENS.
 */
export default async function ImportRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/import">) {
  const { tenantId } = await params;
  const query = await searchParams;
  const source = query.source;
  const got = await leadDeskContext(tenantId, ["owner", "admin", "sales"]);
  if (!got.ok) return got.page;
  const { accessToken, role } = got.ctx;
  if (role !== "owner" && role !== "admin" && role !== "sales") notFound();
  const ctx = { token: accessToken, tenantId };
  const canConfirm = role === "owner" || role === "admin";
  let recent, sheets;
  try {
    [recent, sheets] = await Promise.all([recentImports(ctx), canConfirm ? sheetState(ctx) : Promise.resolve(null)]);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  const lang = await getLang();
  const tick = jobsScreens() !== "off";
  const words = wordsFor(lang, ["li.", "al.", ...(tick ? ["jobs.trust.consent"] : [])]);
  const base = `/app/tenants/${tenantId}`;
  // the real-data door: the Owner's four ticks before real customers (owner, 14 Dec 2026)
  const door = await doorBox({ token: accessToken, tenantId, role, lang, back: "/import", answer: query.door });
  // "Add leads" with no way chosen yet: the four ways first (owner, 14 Dec 2026), the import screen only once one is picked
  if (source === undefined) {
    // people who visited and agreed to a call: only while the API has the part switched on (a read that fails draws no card), and only with the task screens, where the call plan is approved
    const visits = taskScreens() !== "off" && (await readVisitSettings(accessToken, tenantId, lang).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null))) !== null;
    return (
      <main className={pageMain} lang={lang}>
        <PageTop title={words["li.list.heading"] ?? "Add leads"} sub={words["li.sub"]} />
        {door}
        <AddLeadsChooser words={words} base={base} visits={visits} />
      </main>
    );
  }
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["li.list.heading"] ?? "Add leads from a list"} sub={words["li.sub"]} action={<Link href={`${base}/import`} className={btnQuiet}>{words["li.choose.other"] ?? "Choose another way"}</Link>} />
      {door}
      <LazyAddLeads
        words={words}
        start={startOf(source)}
        base={base}
        role={role}
        test={importMode() === "mock"}
        fileEndpoint={`${base}/import/send`}
        sheets={sheets?.mode === "ok" ? { access: sheets.access, links: sheets.links } : null}
        recent={recent.mode === "ok" ? recent.items.slice(0, 10).map((i) => ({ id: i.import_id, at: i.created_at, source: i.source, added: i.counts.ready, already: i.counts.duplicates_merged + i.counts.duplicates_in_file, invalid: i.counts.invalid })) : null}
        actions={{
          read: readLeadsAction.bind(null, tenantId),
          preview: previewLeadsAction.bind(null, tenantId),
          import: importLeadsAction.bind(null, tenantId),
          createLink: createSheetLinkAction.bind(null, tenantId),
          linkAct: sheetLinkAction.bind(null, tenantId),
          listLinks: sheetLinksAction.bind(null, tenantId),
        }}
      />
      {sheets && sheets.mode === "unavailable" ? (
        <div role="alert" data-part="links-unavailable" className={alertBox}>
          <p className="m-0">{words["li.links.unavailable"]}</p>
          <ReloadButton label={words["li.reload"] ?? "Reload the page"} />
        </div>
      ) : null}
      {recent.mode === "unavailable" ? (
        <p data-part="recent-unavailable" className={mutedText}>{words["li.recent.unavailable"]}</p>
      ) : null}
    </main>
  );
}
