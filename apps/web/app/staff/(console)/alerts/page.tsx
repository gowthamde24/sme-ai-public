import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { ackAlertAction } from "@/app/staff/ops-actions";
import { SystemHealth } from "@/components/v2/app/staff/OverviewParts";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { ALERT_ACK, ALERT_READ, HOOKS_READ, readAlerts, readHookFailures } from "@/lib/staff/ops-source";
import { OPS } from "@/lib/staff/ops-words";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Alerts · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const day = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));

/** Staff console, "Alerts" (planner's P0, 13 Dec 2026): the system checks of the Overview, the API's alerts with Acknowledge (a plain form, no script), and the businesses whose webhooks keep failing. Owner, Support and Finance open it (the database's alert list); Acknowledge is for the Owner and Finance only (admin_alert_ack), the failing webhooks for the Owner and Support only (18 Dec 2026). */
export default async function AlertsPage({ searchParams }: PageProps<"/staff/alerts">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (!ALERT_READ.includes(overview.role)) return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const canAck = ALERT_ACK.includes(overview.role);
  const seesHooks = HOOKS_READ.includes(overview.role);
  const q = await searchParams;
  const all = q.all === "1";
  const [alerts, hooks] = await Promise.all([readAlerts(overview.role, all), seesHooks ? readHookFailures(overview.role) : Promise.resolve(null)]);
  if (!alerts.ok && alerts.failure === "signed_out") redirect("/staff/signed-out");
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role") ?? "";
  const toggle = `/staff/alerts?${new URLSearchParams({ ...(all ? {} : { all: "1" }), ...(role ? { role } : {}) }).toString()}`;
  return (
    <>
      <Topbar title={OPS.alertsTitle} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="alerts-page">
        <p className="sc-note">{OPS.alertsNote}</p>
        {q.done === "ack" ? <p role="status" className="sc-ok">{OPS.ackDone}</p> : null}
        {q.failed ? <p role="alert" className="sc-err">{OPS.ackFailed}</p> : null}
        {overview.health ? <SystemHealth components={overview.health.components} /> : null}
        <section className="sc-card sc-pad" aria-label={OPS.alertsTitle} data-part="alerts">
          <div className="sc-cardhead">
            <h2 className="sc-h2">{OPS.alertsTitle}</h2>
            <Link className="sc-btn" href={toggle} prefetch={false}>{all ? OPS.showOpen : OPS.showAll}</Link>
          </div>
          {!alerts.ok ? (
            <p className="sc-mut sc-quiet">{TEXT.unavailableBody}</p>
          ) : alerts.data.length === 0 ? (
            <p className="sc-mut sc-quiet">{OPS.noAlerts}</p>
          ) : (
            <ul className="sc-rows">
              {alerts.data.map((a) => (
                <li key={a.id} data-id={a.id} data-kind={a.kind}>
                  <div>
                    <b>{a.title}</b>
                    <small className="sc-mut">{[a.detail, day(a.at)].filter(Boolean).join(" · ")}</small>
                  </div>
                  <div className="sc-rowtags">
                    <span className={`sc-pill ${a.severity === "over" ? "bad" : "warn"}`}>{a.severity === "over" ? OPS.over : OPS.warn}</span>
                    {a.acknowledged ? (
                      <span className="sc-pill">{OPS.acked}</span>
                    ) : !canAck ? (
                      <small className="sc-mut" data-part="ack-not-yours">{OPS.ackNotYours}</small>
                    ) : (
                      <form action={ackAlertAction.bind(null, a.id, role)}>
                        <button type="submit" className="sc-btn" data-part="ack">{OPS.ack}</button>
                      </form>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
        {/* the failing webhooks: the Owner and Support (Finance cannot read them) */}
        {hooks ? (
        <section className="sc-card sc-pad" aria-label={OPS.hooksTitle} data-part="webhook-failures">
          <h2 className="sc-h2">{OPS.hooksTitle}</h2>
          <p className="sc-note">{OPS.hooksNote}</p>
          {!hooks.ok ? (
            <p className="sc-mut sc-quiet">{TEXT.unavailableBody}</p>
          ) : hooks.data.length === 0 ? (
            <p className="sc-mut sc-quiet">{OPS.noHooks}</p>
          ) : (
            <ul className="sc-rows">
              {hooks.data.map((h) => (
                <li key={h.endpointId}>
                  <div>
                    <b>{h.business}</b>
                    <small className="sc-mut">{[h.since ? OPS.failingSince(day(h.since)) : null, OPS.dead(h.dead7d), h.events.join(", ") || null].filter(Boolean).join(" · ")}</small>
                    {h.lastError || h.lastStatus ? <small className="sc-mut">{OPS.lastError}: {[h.lastStatus ? `HTTP ${h.lastStatus}` : null, h.lastError].filter(Boolean).join(" · ")}</small> : null}
                  </div>
                  <div className="sc-rowtags">
                    <Link className="sc-btn" href={`/staff/businesses?q=${encodeURIComponent(h.business)}${keep ? `&${keep.replace(/^\?/, "")}` : ""}`} prefetch={false}>Open</Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
        ) : null}
      </div>
    </>
  );
}
