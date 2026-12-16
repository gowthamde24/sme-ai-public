import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { GrievanceStep, ShowContact } from "@/components/v2/app/staff/PrivacyForms";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { dateTime, shortDate } from "@/lib/staff/format";
import { loadStaff } from "@/lib/staff/load";
import { canSeePrivacy, readGrievance } from "@/lib/staff/privacy";
import { PRIV, daysText, daysTone, isOpen } from "@/lib/staff/privacy-words";
import { TEXT } from "@/lib/staff/words";
import { PreText } from "@/components/v2/app/staff/PreText";

export const metadata: Metadata = { title: "Privacy request · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/**
 * One privacy request (owner and support): what the person asked and wrote, the 30-day clock, the name and contact MASKED until "Show contact" (a reason, in the staff log), recording a step (forward only, a note to close),
 * and the request's history. Reading this page is in the staff log (the API writes it). The outcome is never mailed by us.
 */
export default async function GrievancePage({ params }: PageProps<"/staff/privacy/[id]">) {
  const state = await loadStaff();
  if (!state.ok) return null;
  const { overview, keep } = state.data;
  if (!canSeePrivacy(overview.role)) return <InlineScreen title={PRIV.notForRoleTitle} body={PRIV.notForRoleBody} keep={keep} />;
  const { id } = await params;
  const back = <div><Link className="sc-back" href={`/staff/privacy${keep}`}>{PRIV.back}</Link></div>;
  const got = /^[0-9a-f-]{36}$/i.test(id) ? await readGrievance(overview.role, id) : ({ ok: false, failure: "not_found" } as const);
  if (!got.ok) {
    if (got.failure === "signed_out") redirect("/staff/signed-out");
    return (
      <>
        <Topbar title={PRIV.title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
        {back}
        <section className="sc-card sc-pad" role="alert" data-part="grievance-missing">
          <p className="sc-note">{got.failure === "not_found" ? PRIV.notFound : got.failure === "no_access" ? PRIV.notForRoleBody : TEXT.unavailableBody}</p>
        </section>
      </>
    );
  }
  const g = got.data;
  const open = isOpen(g.status);
  return (
    <>
      <Topbar title={g.reference} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      {back}
      <div className="sc-analysis" data-part="grievance">
        <section className="sc-card sc-pad" aria-label={g.reference}>
          <div className="sc-cardhead">
            <h2 className="sc-h2">{PRIV.kind[g.kind]}</h2>
            <span className={`sc-pill ${daysTone(g.daysLeft, open)}`} data-part="clock">{open ? daysText(g.daysLeft) : PRIV.status[g.status]}</span>
          </div>
          <ul className="sc-list">
            <li className="sc-li"><span>Status</span><b>{PRIV.status[g.status]}</b></li>
            <li className="sc-li"><span>{PRIV.received}</span><b>{dateTime(g.receivedAt)}</b></li>
            <li className="sc-li"><span>{PRIV.due}</span><b>{shortDate(g.dueAt)}</b></li>
            {g.language ? <li className="sc-li"><span>{PRIV.language}</span><b>{g.language}</b></li> : null}
            <li className="sc-li"><span>{PRIV.name}</span><b data-part="masked-name">{g.name}</b></li>
            <li className="sc-li"><span>{PRIV.contact}</span><b data-part="masked-contact">{g.contact}</b></li>
            {g.closedAt ? <li className="sc-li"><span>{PRIV.closedAt}</span><b>{dateTime(g.closedAt)}</b></li> : null}
          </ul>
          <h3 className="sc-h2">{PRIV.details}</h3>
          <PreText part="details">{g.details}</PreText>
          {g.resolutionNote ? (
            <>
              <h3 className="sc-h2">{PRIV.resolution}</h3>
              <PreText>{g.resolutionNote}</PreText>
            </>
          ) : null}
        </section>
        <section className="sc-card sc-pad" aria-label={PRIV.showTitle}>
          <h2 className="sc-h2">{PRIV.showTitle}</h2>
          <p className="sc-note">{PRIV.masked}</p>
          <p className="sc-note-inline">{PRIV.notMailed}</p>
          <ShowContact id={g.id} />
        </section>
        <section className="sc-card sc-pad" aria-label={PRIV.stepTitle}>
          <h2 className="sc-h2">{PRIV.stepTitle}</h2>
          <GrievanceStep key={g.status} id={g.id} status={g.status} />
        </section>
        <section className="sc-card sc-pad" aria-label={PRIV.history}>
          <h2 className="sc-h2">{PRIV.history}</h2>
          {g.events.length === 0 ? <p className="sc-mut">{PRIV.noHistory}</p> : (
            <ul className="sc-rows" data-part="history">
              {g.events.map((e, i) => <li key={`${e.at}-${i}`}><div><b>{PRIV.event[e.kind]}</b>{e.note ? <small className="sc-mut">{e.note}</small> : null}</div><small className="sc-mut">{dateTime(e.at)}</small></li>)}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
