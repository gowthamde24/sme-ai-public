import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { MissingCard } from "@/components/v2/app/staff/MissingCard";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { WaitlistRemove } from "@/components/v2/app/staff/PrivacyForms";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { CTL } from "@/lib/staff/control-words";
import { shortDate } from "@/lib/staff/format";
import { loadStaff } from "@/lib/staff/load";
import { GRIEVANCE_FILTERS, type GrievanceFilter, type PrivacyQueue, canRemoveFromWaitlist, canSeePrivacy, readGrievances, readPrivacyQueue } from "@/lib/staff/privacy";
import { PRIV, daysText, daysTone, isOpen } from "@/lib/staff/privacy-words";

export const metadata: Metadata = { title: "Privacy · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

function Queue({ q, owner }: { q: PrivacyQueue; /** the staff Owner: "Cancel deletion" on the owner's written request (C1's PR-8) */ owner: boolean }) {
  const counts = Object.entries(q.counts).filter(([k]) => PRIV.counts[k]);
  return (
    <section className="sc-card sc-pad" aria-label={PRIV.queueTitle} data-part="privacy-queue">
      <h2 className="sc-h2">{PRIV.queueTitle}</h2>
      <p className="sc-note">{PRIV.queueIntro}</p>
      <ul className="sc-rows" data-part="privacy-counts">
        {counts.map(([k, n]) => <li key={k}><span>{PRIV.counts[k]}</span><b>{n}</b></li>)}
      </ul>
      <h3 className="sc-h2">{PRIV.deletions}</h3>
      {q.deletions.length === 0 ? <p className="sc-mut">{PRIV.queueNone}</p> : (
        <ul className="sc-rows" data-part="deletions">
          {q.deletions.map((d) => (
            <li key={d.id}>
              <div><b>{PRIV.deletionKind[d.kind]}{d.businessName ? ` · ${d.businessName}` : ""}</b><small className="sc-mut">Asked {shortDate(d.requestedAt)}{d.blockedReason ? ` · blocked: ${PRIV.blocked[d.blockedReason] ?? d.blockedReason}` : ""}</small></div>
              <span className={`sc-pill ${d.status === "blocked" ? "warn" : ""}`}>{d.status === "blocked" ? PRIV.deletionStatus.blocked : PRIV.runsIn(d.daysLeft)}</span>
              {/* the API needs the business (C1's PR-8): a workspace request is confirmed with its name, a member's own account request with CANCEL-DELETION */}
              {owner && d.tenantId && (d.kind === "account" || d.businessName) ? <ControlButton label={CTL.deletionCancel} title={CTL.deletionCancel} intro={CTL.deletionCancelIntro} request={{ kind: "deletion_cancel", tenantId: d.tenantId, requestId: d.id }} confirm={d.kind === "workspace" ? d.businessName : "CANCEL-DELETION"} part="deletion-cancel" /> : null}
            </li>
          ))}
        </ul>
      )}
      <h3 className="sc-h2">{PRIV.workspaceGrievances}</h3>
      {q.workspaceGrievances.length === 0 ? <p className="sc-mut">{PRIV.queueNone}</p> : (
        <ul className="sc-rows" data-part="workspace-grievances">
          {q.workspaceGrievances.map((g) => (
            <li key={g.id}>
              <div><b>{g.businessName}</b><small className="sc-mut">{PRIV.kind[g.kind]} · {PRIV.status[g.status]}</small></div>
              <span className={`sc-pill ${daysTone(g.daysLeft, isOpen(g.status))}`}>{daysText(g.daysLeft)}</span>
            </li>
          ))}
        </ul>
      )}
      <h3 className="sc-h2">{PRIV.exports}</h3>
      {q.exports.length === 0 ? <p className="sc-mut">{PRIV.queueNone}</p> : (
        <ul className="sc-rows" data-part="exports">
          {q.exports.map((x) => <li key={x.id}><span>{x.scope === "person" ? "A person's data" : "A workspace"} · asked {shortDate(x.requestedAt)}</span><span className="sc-pill">{x.status === "running" ? "Running" : "Queued"}</span></li>)}
        </ul>
      )}
      <h3 className="sc-h2">{PRIV.erasures}</h3>
      {q.erasures.length === 0 ? <p className="sc-mut">{PRIV.queueNone}</p> : (
        <ul className="sc-rows" data-part="erasures">
          {q.erasures.map((x) => <li key={x.id}><span>{x.businessName} · asked {shortDate(x.requestedAt)}</span><span className="sc-pill">Runs after {shortDate(x.executeAfter)}</span></li>)}
        </ul>
      )}
    </section>
  );
}

/**
 * Staff console, "Privacy" (owner and support; C1's admin-privacy-requests.md, 16 Dec 2026): the public form's requests with their 30-day clock (Open, Overdue, All; oldest answer date first), the platform's open privacy
 * queues (read only) and, for the owner, removing a person from the waitlist. Each read may be missing on a server that does not have it yet: that part says "Not available yet". The outcome is never mailed by us.
 */
export default async function PrivacyPage({ searchParams }: PageProps<"/staff/privacy">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  const role = overview.role;
  if (!canSeePrivacy(role)) return <InlineScreen title={PRIV.notForRoleTitle} body={PRIV.notForRoleBody} keep={keep} />;
  const q = await searchParams;
  const filter: GrievanceFilter = GRIEVANCE_FILTERS.find((f) => f === q.status) ?? "open";
  const cursor = typeof q.cursor === "string" && q.cursor.length <= 400 ? q.cursor : null;
  const [list, queue] = await Promise.all([readGrievances(role, filter, cursor), readPrivacyQueue(role)]);
  if ((!list.ok && list.failure === "signed_out") || (!queue.ok && queue.failure === "signed_out")) redirect("/staff/signed-out");
  const mockRole = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const href = (extra: Record<string, string>) => `/staff/privacy?${new URLSearchParams({ ...(mockRole ? { role: mockRole } : {}), ...extra }).toString()}`;
  return (
    <>
      <Topbar title={PRIV.title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="privacy">
        <section className="sc-card sc-pad" data-part="privacy-intro">
          <p className="sc-note">{PRIV.intro}</p>
          <p className="sc-note-inline" data-part="not-mailed">{PRIV.notMailed}</p>
        </section>
        {!list.ok ? (
          <MissingCard got={list} title={PRIV.listTitle} />
        ) : (
          <section className="sc-card sc-pad" aria-label={PRIV.listTitle} data-part="grievances">
            <div className="sc-cardhead">
              <h2 className="sc-h2">{PRIV.listTitle}</h2>
              <nav className="sc-chips" aria-label="Show">
                {GRIEVANCE_FILTERS.map((f) => <Link key={f} className="sc-chip" href={href(f === "open" ? {} : { status: f })} aria-current={f === filter ? "true" : undefined}>{PRIV.filters[f]}</Link>)}
              </nav>
            </div>
            {list.data.items.length === 0 ? (
              <p className="sc-mut">{PRIV.none}</p>
            ) : (
              <ul className="sc-rows">
                {list.data.items.map((g) => (
                  <li key={g.id} data-grievance={g.reference}>
                    <div>
                      <Link href={`/staff/privacy/${g.id}${keep}`}><b>{g.reference}</b></Link>
                      <small className="sc-mut">{PRIV.kind[g.kind]} · {PRIV.status[g.status]} · {PRIV.received} {shortDate(g.receivedAt)} · {PRIV.due} {shortDate(g.dueAt)}</small>
                    </div>
                    <span className={`sc-pill ${daysTone(g.daysLeft, isOpen(g.status))}`} data-part="clock">{isOpen(g.status) ? daysText(g.daysLeft) : PRIV.status[g.status]}</span>
                  </li>
                ))}
              </ul>
            )}
            {list.data.nextCursor ? <p><Link className="sc-back" href={href({ ...(filter === "open" ? {} : { status: filter }), cursor: list.data.nextCursor })}>{PRIV.older} →</Link></p> : null}
          </section>
        )}
        {queue.ok ? <Queue q={queue.data} owner={role === "owner"} /> : <MissingCard got={queue} title={PRIV.queueTitle} />}
        {canRemoveFromWaitlist(role) ? (
          <section className="sc-card sc-pad" aria-label={PRIV.wlTitle} data-part="waitlist">
            <h2 className="sc-h2">{PRIV.wlTitle}</h2>
            <p className="sc-note">{PRIV.wlIntro}</p>
            <WaitlistRemove />
          </section>
        ) : null}
      </div>
    </>
  );
}
