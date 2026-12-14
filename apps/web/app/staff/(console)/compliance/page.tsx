import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { HOURS, readAbandoned } from "@/lib/staff/compliance";
import { loadStaff } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Compliance · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/**
 * Staff console, "Compliance" (owner, support, finance): the calling rules in numbers (answered outgoing calls that ended without a person, against the 3% line; per business), the businesses with calling complaints
 * (10 days; at 5 their outgoing calls pause), and the privacy work in progress (deletions, exports, erasures: the Overview's count). Read only; numbers and business names only.
 */
export default async function CompliancePage({ searchParams }: PageProps<"/staff/compliance">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role === "viewer") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const q = await searchParams;
  const hours = q.hours === "168" ? 168 : 24;
  const got = await readAbandoned(overview.role, hours);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const href = (h: number) => `/staff/compliance?${new URLSearchParams({ hours: String(h), ...(role ? { role } : {}) }).toString()}`;
  const open = (name: string) => `/staff/businesses?${new URLSearchParams({ q: name, ...(role ? { role } : {}) }).toString()}`;
  return (
    <>
      <Topbar title="Compliance" envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="compliance">
        <nav className="sc-chips" aria-label="Period">
          {HOURS.map((h) => (
            <Link key={h} className="sc-chip" href={href(h)} aria-current={h === hours ? "true" : undefined} prefetch={false}>{h === 24 ? "Last 24 hours" : "Last 7 days"}</Link>
          ))}
        </nav>
        <section className="sc-card sc-pad" aria-label="Privacy work in progress" data-part="privacy-work">
          <h2 className="sc-h2">Privacy work in progress <span className={`sc-pill ${overview.badges.complianceOpen > 0 ? "warn" : "ok"}`}>{overview.badges.complianceOpen}</span></h2>
          <p className="sc-note">Deletions scheduled or blocked, data exports being made, and erasures running. They finish by themselves; a blocked deletion needs a look.</p>
        </section>
        {!got.ok ? (
          <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />
        ) : (
          <>
            <div className="sc-kps sc-tiles">
              <div className="sc-kp" data-part="answered"><span>Answered outgoing calls</span><b>{got.data.answered}</b></div>
              <div className="sc-kp" data-part="abandoned"><span>Ended without a person</span><b>{got.data.abandoned}</b><small className="sc-dim">{got.data.ratePercent === null ? "–" : `${got.data.ratePercent}%`} of answered</small></div>
              <div className="sc-kp" data-part="alarm"><span>The 3% line</span><b>{got.data.alarm ? "Over" : "Under"}</b><small className="sc-dim">counted from 20 answered calls</small></div>
            </div>
            <section className="sc-card sc-pad" aria-label="Per business" data-part="abandoned-by-business">
              <h2 className="sc-h2">Calls ended without a person, per business</h2>
              {got.data.byBusiness.length === 0 ? (
                <p className="sc-mut sc-quiet">None in this period.</p>
              ) : (
                <ul className="sc-rows">
                  {got.data.byBusiness.map((b) => (
                    <li key={b.tenantId}>
                      <div><b>{b.name}</b><small className="sc-mut">{b.abandoned} of {b.answered} answered</small></div>
                      <div className="sc-rowtags"><Link className="sc-btn" href={open(b.name)} prefetch={false}>Open</Link></div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="sc-card sc-pad" aria-label="Calling complaints" data-part="complaints">
              <h2 className="sc-h2">Calling complaints (10 days)</h2>
              <p className="sc-note">{"At 5 complaints in 10 days a business's outgoing calls pause by themselves."}</p>
              {got.data.complaints.length === 0 ? (
                <p className="sc-mut sc-quiet">No complaints.</p>
              ) : (
                <ul className="sc-rows">
                  {got.data.complaints.map((c) => (
                    <li key={c.tenantId}>
                      <div><b>{c.name}</b><small className="sc-mut">{c.complaints10d} complaints</small></div>
                      <div className="sc-rowtags">
                        {c.paused ? <span className="sc-pill bad">Outgoing calls paused</span> : null}
                        <Link className="sc-btn" href={open(c.name)} prefetch={false}>Open</Link>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </div>
    </>
  );
}
