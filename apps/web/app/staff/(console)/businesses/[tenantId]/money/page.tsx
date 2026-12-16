import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { CreditNote } from "@/components/v2/app/staff/CreditNote";
import { MoneyButton } from "@/components/v2/app/staff/MoneyButton";
import { RefundButton } from "@/components/v2/app/staff/RefundButton";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { indiaDay } from "@/lib/staff/analysis";
import { loadStaff } from "@/lib/staff/load";
import { readBusinessInvoices, readStatement } from "@/lib/staff/money";
import { type Topup, canRefund, readTopups } from "@/lib/staff/topups";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Money · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(iso));
const rupees = (p: number) => `₹${(p / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

/**
 * Staff console, the Money panel of one business (planner's P0 item 2): the wallet statement (owner, support, finance), this year's invoices with Resend and Credit note (owner, finance; support may resend from a
 * ticket later), and Take back credits (owner, finance). Every money step needs a reason; the API logs every read. No authenticator code per action (asked at sign-in only, owner 14 Dec 2026). Refunds of a payment are made at the payment provider: the credit note
 * for one is raised here.
 */
export default async function MoneyPage({ params, searchParams }: PageProps<"/staff/businesses/[tenantId]/money">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  const role = overview.role;
  if (role === "viewer") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const { tenantId } = await params;
  const q = await searchParams;
  if (!UUID.test(tenantId)) return <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
  const name = typeof q.name === "string" && q.name.trim() ? q.name.slice(0, 200) : "This business";
  const before = typeof q.before === "string" && q.before.length <= 80 ? q.before : null;
  const money = role === "owner" || role === "finance";
  const [statement, invoices, topups] = await Promise.all([readStatement(role, tenantId, before), money ? readBusinessInvoices(role, tenantId, name, indiaDay(new Date())) : Promise.resolve(null), money ? readTopups(role, tenantId) : Promise.resolve(null)]);
  if (!statement.ok && statement.failure === "signed_out") redirect("/staff/signed-out");
  const mockRole = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const here = (extra: Record<string, string>) => `/staff/businesses/${tenantId}/money?${new URLSearchParams({ name, ...(mockRole ? { role: mockRole } : {}), ...extra }).toString()}`;
  return (
    <>
      <Topbar title={`Money · ${name}`} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="money-panel">
        {money ? (
          <section className="sc-card sc-pad" aria-label="Actions">
            <div className="sc-cardhead">
              <h2 className="sc-h2">Balance {statement.ok ? statement.data.balanceText : "–"}</h2>
              <MoneyButton kind="debit" tenantId={tenantId} name={name} label="Take back credits" />
            </div>
            <p className="sc-note">Refund a top-up below: it sends the unused credits of that top-up back through Cashfree and makes its credit note. Goodwill credit is on the business page.</p>
          </section>
        ) : null}
        <section className="sc-card sc-pad" aria-label="Statement" data-part="statement">
          <h2 className="sc-h2">Statement</h2>
          {!statement.ok ? (
            <p className="sc-mut sc-quiet">{TEXT.unavailableBody}</p>
          ) : statement.data.items.length === 0 ? (
            <p className="sc-mut sc-quiet">Nothing yet.</p>
          ) : (
            <ul className="sc-rows">
              {statement.data.items.map((i, n) => (
                <li key={`${i.at}-${n}`}>
                  <div>
                    <b>{i.label}</b>
                    <small className="sc-mut">{[when(i.at), i.invoiceNumber].filter(Boolean).join(" · ")}</small>
                  </div>
                  <div className="sc-rowtags">
                    <span className={`sc-pill ${i.amountPaise < 0 ? "" : "ok"}`}>{i.amountText}</span>
                    <span className="sc-mut">→ {i.balanceAfterText}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {statement.ok && (statement.data.nextBefore || before) ? (
            <p className="sc-money-pages">
              {before ? <Link href={here({})} prefetch={false}>← Newest</Link> : null}
              {statement.data.nextBefore ? <Link href={here({ before: statement.data.nextBefore })} prefetch={false}>Older</Link> : null}
            </p>
          ) : null}
        </section>
        {topups ? (
          <section className="sc-card sc-pad" aria-label="Top-ups" data-part="topups">
            <h2 className="sc-h2">Top-ups</h2>
            {!topups.ok ? (
              <p className="sc-mut sc-quiet">{TEXT.unavailableBody}</p>
            ) : topups.data.length === 0 ? (
              <p className="sc-mut sc-quiet">No top-ups yet.</p>
            ) : (
              <ul className="sc-rows">
                {topups.data.map((t) => (
                  <li key={t.orderId} data-order={t.orderId}>
                    <div>
                      <b>{t.totalText}</b>
                      <small className="sc-mut">{[when(t.paidAt ?? t.createdAt), t.invoiceNumber, t.state === "paid" ? null : t.state].filter(Boolean).join(" · ")}</small>
                    </div>
                    <div className="sc-rowtags">
                      <TopupRefundState t={t} />
                      {canRefund(t) ? <RefundButton tenantId={tenantId} orderId={t.orderId} amountText={t.refundableText} invoice={t.invoiceNumber} name={name} /> : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ) : null}
        {invoices ? (
          <section className="sc-card sc-pad" aria-label="Invoices" data-part="business-invoices">
            <h2 className="sc-h2">Invoices this year</h2>
            {!invoices.ok ? (
              <p className="sc-mut sc-quiet">{TEXT.unavailableBody}</p>
            ) : invoices.data.length === 0 ? (
              <p className="sc-mut sc-quiet">No invoices this year.</p>
            ) : (
              <ul className="sc-rows">
                {invoices.data.map((r) => (
                  <li key={r.id} data-number={r.number}>
                    <div>
                      <b>{r.number}</b>
                      <small className="sc-mut">{[r.kind.replace(/_/g, " "), when(r.issuedAt), r.againstNumber ? `against ${r.againstNumber}` : null].filter(Boolean).join(" · ")}</small>
                    </div>
                    <div className="sc-rowtags">
                      <span className="sc-pill">{rupees(r.totalPaise)}</span>
                      <MoneyButton kind="resend" tenantId={tenantId} number={r.number} name={name} label="Resend" />
                      {r.kind !== "credit_note" && r.creditablePaise > 0 ? <CreditNote tenantId={tenantId} number={r.number} business={name} creditablePaise={r.creditablePaise} /> : null}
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

/** Where a top-up's refund stands, in words: with the bank, refunded with its credit note, failed (the credits came back; it may be tried again), or nothing left to refund. */
function TopupRefundState({ t }: { t: Topup }) {
  if (t.refundStatus === "pending") return <span className="sc-pill" data-refund="pending">Refund started, waiting for the bank</span>;
  if (t.refundStatus === "done" || t.refunded) return <span className="sc-pill ok" data-refund="done">Refunded{t.creditNoteNumber ? ` · ${t.creditNoteNumber}` : ""}</span>;
  if (t.refundStatus === "failed") return <span className="sc-pill" data-refund="failed">Last refund failed; the credits came back</span>;
  if (t.state === "paid" && t.refundablePaise === 0) return <span className="sc-mut" data-refund="none">All used, nothing to refund</span>;
  return null;
}
