import { bool, iso, list, nstr, optStr, rec, str } from "@/lib/api/shape";

/** "Talk to us" messages from the public pages, for staff (C1's docs/contracts/contact-form.md): `GET /v1/admin/contact-requests`, the Owner and Support; the API writes every read to the staff log. Newest first. */
export type ContactRequest = { reference: string; name: string; phone: string | null; email: string | null; businessKind: string | null; goodTime: string | null; sells: string | null; /** the person's own, never pre-ticked "you may call me about this" */ callOk: boolean; at: string };

export function parseContacts(raw: unknown): ContactRequest[] {
  return list(rec(raw, "contact_requests").items, "contact_requests.items", 200).map((row) => {
    const x = rec(row, "contact_request");
    return {
      reference: str(x.reference, "reference", 40),
      name: nstr(x.name, "name", 200),
      phone: optStr(x.phone, "phone", 60),
      email: optStr(x.email, "email", 320),
      businessKind: optStr(x.business_kind, "business_kind", 120),
      goodTime: optStr(x.good_time, "good_time", 120),
      sells: optStr(x.sells, "sells", 400),
      callOk: x.call_ok === undefined || x.call_ok === null ? false : bool(x.call_ok, "call_ok"),
      at: iso(x.created_at, "created_at"),
    };
  });
}

/** The console's sample (mock mode): made-up people, labelled as a sample by the console itself. */
export const SAMPLE_CONTACTS_JSON = {
  items: [
    { reference: "TQ-SAMPLE01", name: "Sample Visitor A", phone: "00000 00000", email: null, business_kind: "other", good_time: "morning", sells: "Made-up products", call_ok: true, created_at: "2026-11-30T05:10:00Z" },
    { reference: "TQ-SAMPLE02", name: "Sample Visitor B", phone: null, email: "visitor@example.test", business_kind: "other", good_time: "evening", sells: null, call_ok: false, created_at: "2026-11-29T12:00:00Z" },
  ],
};
