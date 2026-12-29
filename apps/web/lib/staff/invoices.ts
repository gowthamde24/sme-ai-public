import { bad, int, optStr, rec, str } from "@/lib/api/shape";

/**
 * The staff invoice register (C1's contract, 30 Nov 2026): `GET /v1/admin/money/invoices?from&to&limit&cursor&kind&q` -> the rows of a page and the TOTALS OF THE WHOLE filtered range (invoices, credit notes,
 * and invoices less credit notes), and `POST /v1/admin/businesses/{t}/invoices/{number}/credit-note`. CGST, SGST and IGST are 0 while the seller has no GSTIN. Pure readers.
 */
export const INVOICE_KINDS = ["subscription", "topup", "payg_fee", "credit_note"] as const;
export type InvoiceKind = (typeof INVOICE_KINDS)[number];
export type InvoiceRow = {
  id: string; number: string; kind: InvoiceKind; tenantId: string; businessName: string; shopGstin: string | null; buyerStateCode: string | null;
  subtotalPaise: number; cgstPaise: number; sgstPaise: number; igstPaise: number; gstPaise: number; totalPaise: number; issuedAt: string;
  againstNumber: string | null; creditNotes: string[]; creditedPaise: number; creditablePaise: number;
};
export type Sums = { subtotalPaise: number; cgstPaise: number; sgstPaise: number; igstPaise: number; gstPaise: number; totalPaise: number };
export type Register = { items: InvoiceRow[]; nextCursor: string | null; totals: { invoices: Sums & { count: number }; creditNotes: Sums & { count: number }; net: Sums } };
export type CreditNoteDone = { number: string; totalPaise: number; gstPaise: number; againstNumber: string; replayed: boolean };

const BIG = 1_000_000_000_000;
const money = (v: unknown, name: string): number => int(v, name, -BIG, BIG);
function sums(json: unknown, name: string): Sums {
  const x = rec(json, name);
  return { subtotalPaise: money(x.subtotal_paise, "subtotal_paise"), cgstPaise: money(x.cgst_paise, "cgst_paise"), sgstPaise: money(x.sgst_paise, "sgst_paise"), igstPaise: money(x.igst_paise, "igst_paise"), gstPaise: money(x.gst_paise, "gst_paise"), totalPaise: money(x.total_paise, "total_paise") };
}
const counted = (json: unknown, name: string): Sums & { count: number } => ({ ...sums(json, name), count: int(rec(json, name).count, "count", 0, 10_000_000) });
function row(json: unknown): InvoiceRow {
  const x = rec(json, "invoice row");
  const kind = INVOICE_KINDS.find((k) => k === x.kind);
  if (!kind) bad("kind");
  return {
    ...sums(x, "invoice row"), id: str(x.id, "id", 64), number: str(x.number, "number", 20), kind, tenantId: str(x.tenant_id, "tenant_id", 64), businessName: str(x.business_name, "business_name", 200),
    shopGstin: optStr(x.shop_gstin, "shop_gstin", 20), buyerStateCode: optStr(x.buyer_state_code, "buyer_state_code", 4), issuedAt: str(x.issued_at, "issued_at", 40), againstNumber: optStr(x.against_number, "against_number", 20),
    creditNotes: Array.isArray(x.credit_notes) ? x.credit_notes.slice(0, 50).map((n) => str(n, "credit_notes", 20)) : [], creditedPaise: money(x.credited_paise ?? 0, "credited_paise"), creditablePaise: money(x.creditable_paise ?? 0, "creditable_paise"),
  };
}
export function parseRegister(json: unknown): Register {
  const x = rec(json, "invoice register");
  if (!Array.isArray(x.items) || x.items.length > 200) bad("items");
  const totals = rec(x.totals, "totals");
  return { items: x.items.map(row), nextCursor: optStr(x.next_cursor, "next_cursor", 400), totals: { invoices: counted(totals.invoices, "totals.invoices"), creditNotes: counted(totals.credit_notes, "totals.credit_notes"), net: sums(totals.net, "totals.net") } };
}
export type PaymentsChecked = { checked: number; settled: number; failed: number };
export function parsePaymentsChecked(json: unknown): PaymentsChecked {
  const x = rec(json, "payments check");
  return { checked: int(x.checked, "checked", 0, 100_000), settled: int(x.settled, "settled", 0, 100_000), failed: int(x.failed, "failed", 0, 100_000) };
}
export function parseCreditNote(json: unknown): CreditNoteDone {
  const x = rec(json, "credit note");
  return { number: str(x.number, "number", 20), totalPaise: money(x.total_paise, "total_paise"), gstPaise: money(x.gst_paise, "gst_paise"), againstNumber: str(x.against_number, "against_number", 20), replayed: x.replayed === true };
}

/** "₹1,23,456.78": every register amount to the paisa. */
export const paise = (n: number): string => `${n < 0 ? "-" : ""}₹${(Math.abs(n) / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
/** "1,180" or "1180.50" or "₹ 99.9" -> paise; null for anything else, zero, or more than two places. */
export function parseAmount(text: string): number | null {
  const g = text.replace(/(\d)\s+(?=\d)/g, "$1_").replace(/^\s*rs\.?|\/-\s*$|[\s₹]/gi, "");
  const m = /^(?!\d{3}_)(\d+|\d{1,3}([,_])\d{3}(\2\d{3})*|\d{1,2}([,_])\d{2}(\4\d{2})*\4\d{3})(\.\d*)?$/.test(g) ? /^(\d{1,8})(?:\.(\d{1,2}))?$/.exec(g.replace(/[,_]/g, "")) : null; // a comma only in a grouping place
  if (!m) return null;
  const value = Number(m[1]) * 100 + Number((m[2] ?? "0").padEnd(2, "0"));
  return value > 0 ? value : null;
}
/** The one key of a credit note: one per opened dialog, kept for every retry. A refund already made at the payment provider is keyed `cf<its refund id>`, so the note the provider's own message raises is the same one. */
export function creditNoteKey(refundId: string, fresh: () => string = () => crypto.randomUUID()): string | null {
  const id = refundId.trim();
  const key = id === "" ? `cn-${fresh()}` : `cf${id}`;
  return /^[A-Za-z0-9_-]{8,64}$/.test(key) ? key : null;
}
