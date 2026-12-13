import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { readAudit } from "@/lib/staff/ops-source";
import { OPS } from "@/lib/staff/ops-words";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Audit log · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));

/** Staff console, "Audit log" (owner; GET /v1/admin/audit): who looked at or changed what, with the reason; filter by business or staff id (a plain GET form), 50 a page. */
export default async function AuditPage({ searchParams }: PageProps<"/staff/audit">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role !== "owner") return <InlineScreen title={TEXT.noAccessTitle} body={OPS.auditNote} keep={keep} />;
  const q = await searchParams;
  const pick = (v: unknown) => (typeof v === "string" && UUID.test(v.trim()) ? v.trim() : null);
  const tenantId = pick(q.tenant);
  const staffId = pick(q.staff);
  const cursor = typeof q.cursor === "string" && q.cursor.length > 0 && q.cursor.length <= 400 ? q.cursor : null;
  const got = await readAudit(overview.role, { tenantId, staffId, cursor });
  if (!got.ok) {
    if (got.failure === "signed_out") redirect("/staff/signed-out");
    return <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />;
  }
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const href = (extra: Record<string, string>) => `/staff/audit?${new URLSearchParams({ ...(tenantId ? { tenant: tenantId } : {}), ...(staffId ? { staff: staffId } : {}), ...(role ? { role } : {}), ...extra }).toString()}`;
  return (
    <>
      <Topbar title={OPS.auditTitle} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="audit">
        <p className="sc-note">{OPS.auditNote}</p>
        <form method="get" action="/staff/audit" className="sc-toolrow sc-card sc-pad" data-part="audit-filter">
          {role ? <input type="hidden" name="role" value={role} /> : null}
          <label className="sc-field">
            {OPS.filterBusiness}
            <input className="sc-input" name="tenant" defaultValue={tenantId ?? ""} autoComplete="off" spellCheck={false} />
          </label>
          <label className="sc-field">
            {OPS.filterStaff}
            <input className="sc-input" name="staff" defaultValue={staffId ?? ""} autoComplete="off" spellCheck={false} />
          </label>
          <button type="submit" className="sc-btn">{OPS.filter}</button>
          {tenantId || staffId ? <Link className="sc-btn" href={`/staff/audit${keep}`} prefetch={false}>{OPS.clear}</Link> : null}
        </form>
        <section className="sc-card sc-pad" aria-label={OPS.auditTitle}>
          {got.data.items.length === 0 ? (
            <p className="sc-mut sc-quiet">{OPS.noAudit}</p>
          ) : (
            <ul className="sc-rows" data-part="audit-rows">
              {got.data.items.map((r) => (
                <li key={r.id}>
                  <div>
                    <b>
                      {r.staff} · {r.action.replace(/_/g, " ")}
                    </b>
                    <small className="sc-mut">{[r.target, r.scope, r.tenantId ? `business ${r.tenantId.slice(0, 8)}` : null].filter(Boolean).join(" · ")}</small>
                    {r.reasonCode || r.reasonText ? <small className="sc-mut">{OPS.reason}: {[r.reasonCode?.replace(/_/g, " "), r.reasonText].filter(Boolean).join(": ")}</small> : null}
                  </div>
                  <div className="sc-rowtags">
                    {r.customerVisible ? <span className="sc-pill">{OPS.seenByShop}</span> : null}
                    {r.tenantId ? <Link className="sc-mut" href={href({ tenant: r.tenantId })} prefetch={false}>{OPS.filter}</Link> : null}
                    <time className="sc-mut" dateTime={r.at}>{when(r.at)}</time>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
        <p className="sc-money-pages">
          {cursor ? <Link href={href({})} prefetch={false}>{OPS.newest}</Link> : null}
          {got.data.nextCursor ? <Link href={href({ cursor: got.data.nextCursor })} prefetch={false}>{OPS.older}</Link> : null}
        </p>
      </div>
    </>
  );
}
