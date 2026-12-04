/** The made-up register of the console's sample mode (`STAFF_CONSOLE=mock`) and the tests: one plan invoice, one top-up with a credit note against it, in the API's own shape. Nothing here is a real business or number. */
const row = (over: Record<string, unknown>) => ({
  id: "00000000-0000-4000-8000-000000000001", number: "S19-2627-000001", kind: "subscription", tenant_id: "11111111-1111-4111-8111-111111111111", business_name: "Sample Silks", shop_gstin: null, buyer_state_code: "37",
  subtotal_paise: 199900, cgst_paise: 17991, sgst_paise: 17991, igst_paise: 0, gst_paise: 35982, total_paise: 235882, total_text: "₹2,358.82", issued_at: "2026-11-03T05:00:00Z", against_number: null, credit_notes: [] as string[], credited_paise: 0, creditable_paise: 235882, ...over,
});
const ROWS = [
  row({}),
  row({ id: "00000000-0000-4000-8000-000000000002", number: "S19-2627-000002", kind: "topup", business_name: "Sample Builders", tenant_id: "22222222-2222-4222-8222-222222222222", subtotal_paise: 100000, cgst_paise: 9000, sgst_paise: 9000, gst_paise: 18000, total_paise: 118000, total_text: "₹1,180", issued_at: "2026-11-10T08:30:00Z", credit_notes: ["C19-2627-000001"], credited_paise: 59000, creditable_paise: 59000 }),
  row({ id: "00000000-0000-4000-8000-000000000003", number: "C19-2627-000001", kind: "credit_note", business_name: "Sample Builders", tenant_id: "22222222-2222-4222-8222-222222222222", subtotal_paise: 50000, cgst_paise: 4500, sgst_paise: 4500, gst_paise: 9000, total_paise: 59000, total_text: "₹590", issued_at: "2026-11-12T09:00:00Z", against_number: "S19-2627-000002", creditable_paise: 0 }),
];
const KEYS = ["subtotal_paise", "cgst_paise", "sgst_paise", "igst_paise", "gst_paise", "total_paise"] as const;
const total = (rows: ReturnType<typeof row>[]) => Object.fromEntries(KEYS.map((k) => [k, rows.reduce((n, r) => n + (r[k] as number), 0)])) as Record<(typeof KEYS)[number], number>;

export function registerJson(query: { from: string; to: string; kind: string | null; q: string }) {
  const q = query.q.toLowerCase();
  const rows = ROWS.filter((r) => String(r.issued_at).slice(0, 10) >= query.from && String(r.issued_at).slice(0, 10) <= query.to && (!query.kind || r.kind === query.kind) && (!q || `${r.business_name} ${r.number}`.toLowerCase().includes(q)));
  const invoices = rows.filter((r) => r.kind !== "credit_note");
  const notes = rows.filter((r) => r.kind === "credit_note");
  const a = total(invoices);
  const b = total(notes);
  return { items: rows, next_cursor: null, totals: { invoices: { count: invoices.length, ...a }, credit_notes: { count: notes.length, ...b }, net: Object.fromEntries(KEYS.map((k) => [k, a[k] - b[k]])) } };
}
export const sampleInvoice = (number: string) => ROWS.find((r) => r.number === number && r.kind !== "credit_note") ?? null;
