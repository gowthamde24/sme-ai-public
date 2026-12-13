import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff, staffSource } from "@/lib/staff/load";
import { OPS } from "@/lib/staff/ops-words";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "New ticket · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";


/**
 * Staff console, "New ticket" by hand (POST /v1/admin/support/tickets; owner and support): find the business with the console's search (a GET form, drawn by the server), choose it, then subject, how they reached us and the
 * priority. No script: two plain forms. The new ticket opens when it is made.
 */
export default async function NewTicketPage({ searchParams }: PageProps<"/staff/support/new">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role !== "owner" && overview.role !== "support") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const q = await searchParams;
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const text = typeof q.q === "string" ? q.q.trim().slice(0, 80) : "";
  const { source } = await staffSource();
  const found = text.length >= 2 ? await source.search(text) : null;
  if (found && !found.ok && found.failure === "signed_out") redirect("/staff/signed-out");
  return (
    <>
      <Topbar title={OPS.newTicket} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="new-ticket">
        <p className="sc-note">{OPS.newTicketNote}</p>
        {q.failed ? <p role="alert" className="sc-err">{OPS.ticketFailed}</p> : null}
        <>
            <form method="get" action="/staff/support/new" className="sc-card sc-pad sc-form" data-part="new-ticket-find">
              {role ? <input type="hidden" name="role" value={role} /> : null}
              <label className="sc-field">
                {OPS.findBusiness}
                <input className="sc-input" name="q" defaultValue={text} placeholder={OPS.searchHint} autoComplete="off" />
              </label>
              <button type="submit" className="sc-btn">{OPS.search}</button>
            </form>
            {found ? (
              <section className="sc-card sc-pad" aria-label={OPS.findBusiness}>
                {!found.ok || found.data.businesses.length === 0 ? (
                  <p className="sc-mut sc-quiet">{OPS.noBusiness}</p>
                ) : (
                  <ul className="sc-rows">
                    {found.data.businesses.map((b) => (
                      <li key={b.tenantId}>
                        <div>
                          <b>{b.name}</b>
                          <small className="sc-mut">{[b.town, b.planName].filter(Boolean).join(" · ")}</small>
                        </div>
                        <div className="sc-rowtags">
                          <Link className="sc-btn sc-primary" href={`/staff/support/new/${b.tenantId}?${new URLSearchParams({ name: b.name, ...(role ? { role } : {}) }).toString()}`} prefetch={false}>{OPS.pick}</Link>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ) : null}
          </>
      </div>
    </>
  );
}
