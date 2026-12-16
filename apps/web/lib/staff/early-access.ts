import { bool, int, iso, list, rec, str, uuid, word } from "@/lib/api/shape";

/**
 * "Early access requests" for staff (C1's docs/contracts/early-access-requests.md): `GET /v1/admin/early-access-requests`, the Owner and Support; the API writes every read to the staff log. Newest first, 50 a page.
 * By design the answer has NO phone number and NO e-mail address, and this reader does not look for one: a stray field is simply never read. SERVER-SAFE: no request API here.
 */
export const PAGE_LANGUAGES = ["en", "te", "hi", "kn"] as const;
export type EarlyLang = (typeof PAGE_LANGUAGES)[number];

/** `status` (13 Dec 2026, C1): new | reached | set_up | closed; null when the API does not send it yet. */
export type EarlyAccessRow = { id: string; name: string; businessType: string; town: string; language: string; at: string; helloSent: boolean; status: string | null };
export type EarlyAccessCount = { key: string; count: number };
export type EarlyAccessPage = {
  items: EarlyAccessRow[];
  nextCursor: string | null;
  total: number;
  helloPending: number;
  byBusinessType: EarlyAccessCount[];
  byLanguage: EarlyAccessCount[];
};

const counts = (v: unknown, what: string): EarlyAccessCount[] =>
  list(v, what, 20).map((row) => {
    const x = rec(row, what);
    return { key: word(x.key, `${what}.key`, 40), count: int(x.count, `${what}.count`) };
  });

export function parseEarlyAccess(raw: unknown): EarlyAccessPage {
  const o = rec(raw, "early_access_requests");
  return {
    items: list(o.items, "early_access_requests.items", 50).map((row) => {
      const x = rec(row, "early_access_request");
      return {
        id: uuid(x.id, "id"),
        name: str(x.name, "name", 200),
        businessType: word(x.business_type, "business_type", 40),
        town: str(x.city, "city", 200),
        language: word(x.language, "language", 8),
        at: iso(x.created_at, "created_at"),
        helloSent: bool(x.hello_sent, "hello_sent"),
        status: x.status === undefined || x.status === null ? null : word(x.status, "status", 20),
      };
    }),
    nextCursor: typeof o.next_cursor === "string" && o.next_cursor !== "" ? o.next_cursor : null,
    total: int(o.total, "total"),
    helloPending: int(o.hello_pending, "hello_pending"),
    byBusinessType: counts(o.by_business_type, "by_business_type"),
    byLanguage: counts(o.by_language, "by_language"),
  };
}

/** The page language: `?lang=` of the address, anything else is English. */
export function earlyLangOf(value: unknown): EarlyLang {
  return PAGE_LANGUAGES.find((l) => l === value) ?? "en";
}

/** The console's sample (mock mode): made-up people, labelled as a sample by the console itself. */
export const SAMPLE_EARLY_ACCESS_JSON = {
  items: [
    { id: "00000000-0000-4000-8000-000000000001", name: "Sample Person A", business_type: "other", city: "Sample Town", language: "te", created_at: "2026-12-08T10:00:00Z", hello_sent: true },
    { id: "00000000-0000-4000-8000-000000000002", name: "Sample Person B", business_type: "other", city: "Sample Town", language: "en", created_at: "2026-12-07T09:30:00Z", hello_sent: false },
    { id: "00000000-0000-4000-8000-000000000003", name: "Sample Person C", business_type: "other", city: "Sample City", language: "hi", created_at: "2026-12-06T16:45:00Z", hello_sent: true },
  ],
  next_cursor: null,
  total: 3,
  hello_pending: 1,
  by_business_type: [{ key: "other", count: 3 }],
  by_language: [{ key: "en", count: 1 }, { key: "hi", count: 1 }, { key: "te", count: 1 }],
};
