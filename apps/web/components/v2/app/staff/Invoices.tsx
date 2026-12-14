import Link from "next/link";

import type { InvoiceKind, InvoiceRow, Register, Sums } from "@/lib/staff/invoices";
import { INVOICE_KINDS, paise } from "@/lib/staff/invoices";
import { type Period, type PeriodKind, fyName } from "@/lib/staff/invoice-periods";
import { MONEY } from "@/lib/staff/words";

import { CreditNote } from "./CreditNote";
import { PaymentsCheck } from "./PaymentsCheck";

export type RegisterFilters = { period: Period; kind: InvoiceKind | null; q: string; cursor: string | null; keepRole: string | null };

const BASE = "/staff/invoices";
/** An address of this page: the period, the filters and (for a next page) the cursor. */
export function registerHref(f: RegisterFilters, over: { period?: Record<string, string>; cursor?: string | null } = {}): string {
  const p = new URLSearchParams(over.period ?? f.period.query);
  if (f.kind) p.set("kind", f.kind);
  if (f.q) p.set("q", f.q);
  const cursor = over.cursor === undefined ? null : over.cursor;
  if (cursor) p.set("cursor", cursor);
  if (f.keepRole) p.set("role", f.keepRole);
  return `${BASE}?${p.toString()}`;
}
const day = (iso: string): string => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
const C = MONEY.cols;

function Totals({ totals }: { totals: Register["totals"] }) {
  const line = (key: keyof typeof MONEY.totalsRows, s: Sums, count: number | null) => (
    <tr data-total={key}>
      <td data-label="Business">
        <b>{MONEY.totalsRows[key]}</b>
      </td>
      <td data-label={C.count}>{count ?? "—"}</td>
      <td data-label={C.taxable}>{paise(s.subtotalPaise)}</td>
      <td data-label={C.cgst}>{paise(s.cgstPaise)}</td>
      <td data-label={C.sgst}>{paise(s.sgstPaise)}</td>
      <td data-label={C.igst}>{paise(s.igstPaise)}</td>
      <td data-label={C.gst}>{paise(s.gstPaise)}</td>
      <td data-label={C.total}>
        <b>{paise(s.totalPaise)}</b>
      </td>
    </tr>
  );
  return (
    <section className="sc-card sc-money-card" aria-label={MONEY.totals} data-part="totals">
      <h2>{MONEY.totals}</h2>
      <table className="sc-table">
        <thead>
          <tr>
            {["", C.count, C.taxable, C.cgst, C.sgst, C.igst, C.gst, C.total].map((h, i) => (
              <th key={i} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {line("invoices", totals.invoices, totals.invoices.count)}
          {line("creditNotes", totals.creditNotes, totals.creditNotes.count)}
          {line("net", totals.net, null)}
        </tbody>
      </table>
    </section>
  );
}

function Rows({ items }: { items: InvoiceRow[] }) {
  return (
    <table className="sc-table" data-part="register">
      <thead>
        <tr>
          {[C.number, C.date, C.type, C.business, C.gstin, C.taxable, C.gst, C.total, C.notes, C.action].map((h) => (
            <th key={h} scope="col">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {items.map((r) => (
          <tr key={r.id} data-number={r.number} data-kind={r.kind}>
            <td data-label={C.number}>
              <b>{r.number}</b>
            </td>
            <td data-label={C.date}>{day(r.issuedAt)}</td>
            <td data-label={C.type}>{MONEY.kinds[r.kind]}</td>
            <td data-label={C.business}>{r.tenantId ? <Link href={`/staff/businesses/${r.tenantId}/money?name=${encodeURIComponent(r.businessName)}`} prefetch={false}>{r.businessName}</Link> : r.businessName}</td>
            <td data-label={C.gstin}>{r.shopGstin ?? "—"}</td>
            <td data-label={C.taxable}>{paise(r.subtotalPaise)}</td>
            <td data-label={C.gst}>{paise(r.gstPaise)}</td>
            <td data-label={C.total}>{paise(r.totalPaise)}</td>
            <td data-label={C.notes}>
              {r.kind === "credit_note" ? (
                r.againstNumber ? MONEY.against(r.againstNumber) : "—"
              ) : (
                <span>
                  {r.creditNotes.length ? `${r.creditNotes.join(", ")} · ` : ""}
                  {r.creditablePaise > 0 ? MONEY.left(paise(r.creditablePaise)) : MONEY.fully}
                </span>
              )}
            </td>
            <td data-label="Action">{r.kind !== "credit_note" && r.creditablePaise > 0 ? <CreditNote tenantId={r.tenantId} number={r.number} business={r.businessName} creditablePaise={r.creditablePaise} /> : null}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The register page's body: the period and filters (plain fields, a GET form: no script needed), the downloads, the totals of the whole range and the rows. */
export function InvoiceRegister({ filters, register, download }: { filters: RegisterFilters; register: Register; download: string | null }) {
  const { period, kind, q } = filters;
  const files = (what: "csv" | "zip") => `${BASE}/download?${new URLSearchParams({ file: what, ...period.query, ...(filters.keepRole ? { role: filters.keepRole } : {}) }).toString()}`;
  const years = Array.from({ length: 5 }, (_v, i) => period.fy - 3 + i).filter((y) => y >= 2025);
  return (
    <div className="sc-money">
      <p>{MONEY.intro}</p>
      <nav className="sc-money-tabs" aria-label={MONEY.title}>
        {(Object.keys(MONEY.periods) as PeriodKind[]).map((k) => (
          <Link key={k} href={registerHref(filters, { period: k === "dates" ? { period: "dates", from: period.from, to: period.to } : { period: k } })} aria-current={period.kind === k ? "page" : undefined}>
            {MONEY.periods[k]}
          </Link>
        ))}
      </nav>
      <form method="get" action={BASE} className="sc-money-filters">
        <input type="hidden" name="period" value={period.kind} />
        {filters.keepRole ? <input type="hidden" name="role" value={filters.keepRole} /> : null}
        {period.kind === "month" ? (
          <label className="sc-field">
            {MONEY.month}
            <input className="sc-input" type="month" name="month" defaultValue={period.month} />
          </label>
        ) : null}
        {period.kind === "quarter" || period.kind === "fy" ? (
          <label className="sc-field">
            {MONEY.fy}
            <select className="sc-input" name="fy" defaultValue={String(period.fy)}>
              {years.map((y) => (
                <option key={y} value={y}>
                  {fyName(y)}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {period.kind === "quarter" ? (
          <label className="sc-field">
            {MONEY.quarter}
            <select className="sc-input" name="quarter" defaultValue={String(period.quarter)}>
              {MONEY.quarters.map((name, i) => (
                <option key={name} value={i + 1}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {period.kind === "dates" ? (
          <>
            <label className="sc-field">
              {MONEY.from}
              <input className="sc-input" type="date" name="from" defaultValue={period.from} />
            </label>
            <label className="sc-field">
              {MONEY.to}
              <input className="sc-input" type="date" name="to" defaultValue={period.to} />
            </label>
          </>
        ) : null}
        <label className="sc-field">
          {MONEY.kind}
          <select className="sc-input" name="kind" defaultValue={kind ?? ""}>
            <option value="">{MONEY.kindAll}</option>
            {INVOICE_KINDS.map((k) => (
              <option key={k} value={k}>
                {MONEY.kinds[k]}
              </option>
            ))}
          </select>
        </label>
        <label className="sc-field">
          {MONEY.search}
          <input className="sc-input" name="q" maxLength={80} defaultValue={q} />
        </label>
        <button type="submit" className="sc-btn sc-primary">
          {MONEY.show}
        </button>
      </form>
      <h2 data-part="period">{period.label}</h2>
      <div className="sc-money-files">
        <a className="sc-btn" href={files("csv")} download data-part="csv">
          {MONEY.csv}
        </a>
        <a className="sc-btn" href={files("zip")} download data-part="zip">
          {MONEY.zip}
        </a>
        <p>{MONEY.downloadNote}</p>
      </div>
      {download && MONEY.download[download] ? (
        <p role="alert" className="sc-err">
          {MONEY.download[download]}
        </p>
      ) : null}
      <PaymentsCheck />
      <Totals totals={register.totals} />
      <section className="sc-card sc-money-card" aria-label={MONEY.title}>
        {register.items.length ? <Rows items={register.items} /> : <p className="sc-money-none">{MONEY.none}</p>}
      </section>
      <p className="sc-money-pages">
        {filters.cursor ? <Link href={registerHref(filters)}>{MONEY.first}</Link> : null}
        {register.nextCursor ? <Link href={registerHref(filters, { cursor: register.nextCursor })}>{MONEY.next}</Link> : null}
      </p>
    </div>
  );
}
