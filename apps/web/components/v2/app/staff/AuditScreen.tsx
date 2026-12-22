import Link from "next/link";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { ACTION_CHOICES, TARGET_KINDS, addressParams, filterOf, isFiltered } from "@/lib/staff/audit-filter";
import { loadStaff } from "@/lib/staff/load";
import { readAudit } from "@/lib/staff/ops-source";
import { OPS } from "@/lib/staff/ops-words";
import { TEXT } from "@/lib/staff/words";


const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));

/** Staff console, "Audit log" (owner; GET /v1/admin/audit): who looked at or changed what, with the reason; filter by business or staff id (a plain GET form), 50 a page. */
export async function AuditScreen({ tenantId, query }: { tenantId: string | null; query: Record<string, string | string[] | undefined> }) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role !== "owner") return <InlineScreen title={TEXT.noAccessTitle} body={OPS.auditNote} keep={keep} />;
  const q = query;
  const pick = (v: unknown) => (typeof v === "string" && UUID.test(v.trim()) ? v.trim() : null);
  const staffId = pick(q.staff);
  const cursor = typeof q.cursor === "string" && q.cursor.length > 0 && q.cursor.length <= 400 ? q.cursor : null;
  // C1's PR-11 filters: an action word, India days from/to (both included), the kind of target
  const filter = filterOf(q);
  const got = await readAudit(overview.role, { tenantId, staffId, cursor, filter });
  if (!got.ok) {
    if (got.failure === "signed_out") redirect("/staff/signed-out");
    return <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />;
  }
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  // the business filter is the address (/staff/audit/<business>), never a form field or a query value
  const base = tenantId ? `/staff/audit/${tenantId}` : "/staff/audit";
  const kept: [string, string][] = [...(staffId ? [["staff", staffId] as [string, string]] : []), ...addressParams(filter), ...(role ? [["role", role] as [string, string]] : [])];
  const href = (extra: Record<string, string>) => `${base}?${new URLSearchParams([...kept, ...Object.entries(extra)]).toString()}`;
  // the same rows as a spreadsheet (owner; C1's /audit.csv, at most 5,000 rows)
  const csvHref = `/staff/audit-csv?${new URLSearchParams([...(tenantId ? [["tenant", tenantId] as [string, string]] : []), ...kept]).toString()}`;
  const forBusiness = (id: string) => `/staff/audit/${id}?${new URLSearchParams({ ...(role ? { role } : {}) }).toString()}`;
  return (
    <>
      <Topbar title={OPS.auditTitle} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="audit">
        <p className="sc-note">{OPS.auditNote}</p>
        {tenantId ? <p className="sc-note" data-part="audit-business">{OPS.filterBusiness}: {tenantId}</p> : null}
        <form method="get" action={base} className="sc-toolrow sc-card sc-pad" data-part="audit-filter">
          {role ? <input type="hidden" name="role" value={role} /> : null}
          <label className="sc-field">
            {OPS.filterStaff}
            <input className="sc-input" name="staff" defaultValue={staffId ?? ""} autoComplete="off" spellCheck={false} />
          </label>
          <label className="sc-field">
            {OPS.filterAction}
            <select className="sc-input" name="action" defaultValue={filter.actions[0] ?? ""} data-part="audit-action">
              <option value="">{OPS.anyAction}</option>
              {[...new Set([...filter.actions, ...ACTION_CHOICES])].map((a) => <option key={a} value={a}>{a.replace(/_/g, " ")}</option>)}
            </select>
          </label>
          <label className="sc-field">
            {OPS.filterKind}
            <select className="sc-input" name="kind" defaultValue={filter.targetKind ?? ""} data-part="audit-kind">
              <option value="">{OPS.anyKind}</option>
              {TARGET_KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
          </label>
          <label className="sc-field">{OPS.filterFrom}<input className="sc-input" type="date" name="from" defaultValue={filter.from ?? ""} data-part="audit-from" /></label>
          <label className="sc-field">{OPS.filterTo}<input className="sc-input" type="date" name="to" defaultValue={filter.to ?? ""} data-part="audit-to" /></label>
          <button type="submit" className="sc-btn">{OPS.filter}</button>
          {tenantId || staffId || isFiltered(filter) ? <Link className="sc-btn" href={`/staff/audit${keep}`} prefetch={false}>{OPS.clear}</Link> : null}
          <a className="sc-btn" href={csvHref} download data-part="audit-csv">{OPS.csv}</a>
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
                    {r.tenantId ? <Link className="sc-mut" href={forBusiness(r.tenantId)} prefetch={false}>{OPS.filter}</Link> : null}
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
