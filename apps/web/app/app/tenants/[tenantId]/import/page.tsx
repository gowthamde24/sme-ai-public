import { escalate } from "@/lib/api/failure";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { LazyImportScreen } from "@/components/v2/app/lead-desk/LazyImportScreen";
import { ReloadButton } from "@/components/v2/app/lead-desk/ReloadButton";
import { PageTop } from "@/components/v2/app/parts";
import { indiaClock, indiaDay } from "@/components/v2/app/today/time";
import { Card } from "@/components/v2/app/Card";
import { alertBox, btnQuiet, dataTable, dataTd, dataThCol, dataTr, mutedText, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError } from "@/lib/api/client";
import { importMode, recentImports, sheetState } from "@/lib/lead-desk/imports/source";
import { startOf } from "@/lib/lead-desk/imports/start";
import { jobsScreens } from "@/lib/screens/flag";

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
  const source = (await searchParams).source;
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
  const words = wordsFor(lang, ["li.", ...(tick ? ["jobs.trust.consent"] : [])]);
  const base = `/app/tenants/${tenantId}`;
  const whenOf = (iso: string) => `${indiaDay(iso)} ${indiaClock(iso)}`;
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["li.list.heading"] ?? "Add leads from a list"} sub={words["li.sub"]} action={<Link href={`${base}/add-lead`} className={btnQuiet}>{words["li.one.heading"] ?? "Add one person"}</Link>} />
      <LazyImportScreen
        words={words}
        start={startOf(source)}
        base={base}
        role={role}
        consentTick={tick}
        test={importMode() === "mock"}
        fileEndpoint={`${base}/import/send`}
        sheets={sheets?.mode === "ok" ? { access: sheets.access, links: sheets.links } : null}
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
      <Card className="mt-6" title={words["li.recent.title"]}>
      {recent.mode === "unavailable" ? (
        <p className={mutedText}>{words["li.recent.unavailable"]}</p>
      ) : recent.mode === "ok" && recent.items.length > 0 ? (
        <div className="overflow-x-auto">
          <table className={dataTable}>
            <thead>
              <tr>
                {["when", "source", "rows", "added", "dups", "invalid", "by"].map((c) => (
                  <th key={c} scope="col" className={dataThCol}>
                    {words[`li.col.${c}`]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {recent.items.map((i) => (
                <tr key={i.import_id} className={dataTr}>
                  <td className={dataTd} data-label={words["li.col.when"]}>
                    {whenOf(i.created_at)}
                  </td>
                  <td className={dataTd} data-label={words["li.col.source"]}>
                    {words[`li.tag.${i.source}`] ?? i.source}
                  </td>
                  <td className={dataTd} data-label={words["li.col.rows"]}>
                    {i.rows_read}
                  </td>
                  <td className={dataTd} data-label={words["li.col.added"]}>
                    {i.counts.ready}
                  </td>
                  <td className={dataTd} data-label={words["li.col.dups"]}>
                    {i.counts.duplicates_merged + i.counts.duplicates_in_file}
                  </td>
                  <td className={dataTd} data-label={words["li.col.invalid"]}>
                    {i.counts.invalid}
                  </td>
                  <td className={dataTd} data-label={words["li.col.by"]}>
                    {i.by ?? "-"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className={mutedText}>{words["li.recent.empty"]}</p>
      )}
      </Card>
    </main>
  );
}
