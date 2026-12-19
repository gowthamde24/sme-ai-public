import Link from "next/link";
import { redirect } from "next/navigation";

import { CallLine, duration } from "@/components/v2/app/staff/Business360";
import { HangUpCall } from "@/components/v2/app/staff/HangUpCall";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { pageMarker } from "@/lib/staff/biz360";
import { readCall, readCalls } from "@/lib/staff/biz360-source";
import { B360 } from "@/lib/staff/biz360-words";
import type { StaffState } from "@/lib/staff/load";
import type { Result } from "@/lib/staff/source";
import { TEXT } from "@/lib/staff/words";

/** The calls of one business and one call (C1's business views; owner and support; the open access from the business page, `?access=`). Metadata only, masked. Server markup, no script. SERVER ONLY. */
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit" }).format(new Date(iso));
type Q = Record<string, string | string[] | undefined>;
const str = (v: unknown) => (typeof v === "string" ? v : "");

function refused(got: Result<unknown> & { ok: false }, keep: string) {
  if (got.failure === "signed_out") redirect("/staff/signed-out");
  if (got.failure === "access_required") return <InlineScreen title={TEXT.accessRequiredTitle} body={B360.needAccess} keep={keep} />;
  if (got.failure === "no_access") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  return <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />;
}

export async function CallsScreen({ tenantId, query, state }: { tenantId: string; query: Q; state: StaffState }) {
  const { overview, keep, me } = state;
  const access = str(query.access);
  if (!access || access.length > 80) return <InlineScreen title={TEXT.accessRequiredTitle} body={B360.needAccess} keep={keep} />;
  const state0 = ["failed", "completed", "refused"].includes(str(query.state)) ? str(query.state) : null;
  const direction = ["inbound", "outbound"].includes(str(query.direction)) ? str(query.direction) : null;
  const marker = pageMarker(query, "before_id");
  const got = await readCalls(me.role, tenantId, access, { marker, state: state0, direction });
  if (!got.ok) return refused(got, keep);
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const base = { access, ...(role ? { role } : {}) };
  const href = (extra: Record<string, string>) => `/staff/businesses/${tenantId}/calls?${new URLSearchParams({ ...base, ...(state0 ? { state: state0 } : {}), ...(direction ? { direction } : {}), ...extra }).toString()}`;
  const chip = (label: string, q: Record<string, string>, on: boolean) => (
    <Link className="sc-chip" href={`/staff/businesses/${tenantId}/calls?${new URLSearchParams({ ...base, ...q }).toString()}`} aria-current={on ? "true" : undefined} prefetch={false}>{label}</Link>
  );
  const callHref = (id: string) => `/staff/businesses/${tenantId}/calls/${encodeURIComponent(id)}?${new URLSearchParams(base).toString()}`;
  return (
    <>
      <Topbar title={B360.callsTitle} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="calls">
        <p className="sc-back-row"><Link className="sc-back" href={`/staff/businesses/${tenantId}?${new URLSearchParams(base).toString()}`} prefetch={false}>← {B360.back}</Link></p>
        <p className="sc-note">{B360.callsNote}</p>
        <nav className="sc-chips" aria-label={B360.callsTitle}>
          {chip(B360.any, {}, !state0 && !direction)}
          {chip(B360.inbound, { direction: "inbound" }, direction === "inbound")}
          {chip(B360.outbound, { direction: "outbound" }, direction === "outbound")}
          {chip(B360.failedState, { state: "failed" }, state0 === "failed")}
        </nav>
        <section className="sc-card sc-pad" aria-label={B360.callsTitle}>
          {got.data.items.length === 0 ? <p className="sc-mut sc-quiet">{B360.noCallsList}</p> : <ul className="sc-rows">{got.data.items.map((c) => <CallLine key={c.id} c={c} href={callHref(c.id)} />)}</ul>}
        </section>
        <p className="sc-money-pages">
          {marker ? <Link href={href({})} prefetch={false}>{B360.newest}</Link> : null}
          {got.data.next ? <Link href={`${href({})}&${got.data.next}`} prefetch={false}>{B360.older}</Link> : null}
        </p>
      </div>
    </>
  );
}

export async function CallScreen({ tenantId, callId, query, state }: { tenantId: string; callId: string; query: Q; state: StaffState }) {
  const { overview, keep, me } = state;
  const access = str(query.access);
  if (!access || access.length > 80 || callId.length > 60) return <InlineScreen title={TEXT.accessRequiredTitle} body={B360.needAccess} keep={keep} />;
  const got = await readCall(me.role, tenantId, callId, access);
  if (!got.ok) return refused(got, keep);
  const c = got.data;
  const f = B360.facts;
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const rows: [string, string | null][] = [
    [f.direction, c.direction === "outbound" ? B360.outbound : B360.inbound],
    [f.state, c.state],
    [f.refuse, c.refuseReason],
    [f.endReason, c.endReason],
    [f.outcome, c.outcome],
    [f.category, c.category],
    [f.followUp, c.followUp],
    [f.duration, duration(c.durationS)],
    [f.cost, c.costText],
    [f.provider, c.provider],
    [f.language, c.language],
    [f.customer, c.customer],
    [f.phone, c.phone],
    [f.answered, c.answeredAt ? when(c.answeredAt) : null],
    [f.ended, c.endedAt ? when(c.endedAt) : null],
    [f.disclosed, c.aiDisclosed === null ? null : c.aiDisclosed ? B360.yes : B360.no],
  ];
  return (
    <>
      <Topbar title={`${B360.call} · ${when(c.at)}`} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="call">
        <p className="sc-back-row"><Link className="sc-back" href={`/staff/businesses/${tenantId}/calls?${new URLSearchParams({ access, ...(role ? { role } : {}) }).toString()}`} prefetch={false}>← {B360.backCalls}</Link></p>
        <section className="sc-card sc-pad" aria-label={B360.call}>
          {c.simulated ? <p className="sc-note">{B360.simulated}</p> : null}
          <dl className="sc-facts">
            {rows.filter(([, v]) => v !== null && v !== "").map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
          <p className="sc-note">{B360.callsNote}</p>
          <HangUpCall tenantId={tenantId} callId={c.id} state={c.state} endedAt={c.endedAt} role={me.role} />
        </section>
      </div>
    </>
  );
}
