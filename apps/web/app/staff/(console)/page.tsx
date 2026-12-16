import type { Metadata } from "next";

import { BusinessesCard, CostsCard, Kpis, PrivacyNote, SupportQueue, SystemHealth } from "@/components/v2/app/staff/OverviewParts";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { redirect } from "next/navigation";

import Link from "next/link";

import { readLaunchState } from "@/lib/staff/launch";
import { loadStaff } from "@/lib/staff/load";

export const metadata: Metadata = { title: "Overview · Staff console · Stack19" };
// the figures are read per request, for the signed-in staff member
export const dynamic = "force-dynamic";

/** Staff console, Overview (approved mock approved-mocks/admin-overview.html): the four figures, the support queue, system health, the businesses, our costs and the privacy note, in ONE read of C1's `GET /v1/admin/overview`. A block the role does not get is not drawn. */
export default async function OverviewPage() {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  // a viewer has the analysis pages only (13 Dec 2026)
  if (state.data.overview.role === "viewer") redirect(`/staff/signups${state.data.keep}`);
  const o = state.data.overview;
  // the owner's quiet line about the LAUNCH switch (14 Dec 2026): launched since when, or not yet with the way to the Launch page; nothing when it cannot be read
  const launch = o.role === "owner" ? await readLaunchState("owner") : null;
  const since = launch?.ok && launch.data.open && launch.data.since ? new Date(launch.data.since).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" }) : null;
  return (
    <>
      <Topbar title="Overview" envLabel={o.environment.label} generatedAt={o.generatedAt} />
      {launch?.ok ? (
        <p className="sc-note" data-part="launch-line" data-open={launch.data.open ? "yes" : "no"}>
          {launch.data.open ? <>Launched: open for sign-ups{since ? ` since ${since}` : ""}.</> : <>Not launched yet: public sign-up is closed. </>}{" "}
          <Link href={`/staff/launch${state.data.keep}`} prefetch={false}>
            {launch.data.open ? "Launch page" : "Open the Launch page"}
          </Link>
        </p>
      ) : null}
      <Kpis kpis={o.kpis} />
      <div className={o.supportQueue ? "sc-g2" : "sc-g2 sc-one"}>
        {o.supportQueue ? <SupportQueue queue={o.supportQueue} /> : null}
        <SystemHealth components={o.health.components} />
      </div>
      <div className={o.costs ? "sc-g2 sc-biz" : "sc-g2 sc-one"}>
        <BusinessesCard rows={o.businesses} total={o.badges.businesses} nowIso={o.generatedAt} />
        {o.costs ? <CostsCard costs={o.costs} since={o.kpis.margin?.costsRecordedSince ?? null} /> : null}
      </div>
      <PrivacyNote />
    </>
  );
}
