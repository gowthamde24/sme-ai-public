import { ApiContractError, ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, list, rec, str } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * A business's top-ups and their refund (C1's admin-topups-refund.md, PR #1524; staff owner and finance; each look is in the staff log). The list asks the payment provider about an unfinished refund first,
 * so it shows the truth. A refund sends back `refundable_paise` (the unused credits of that top-up, GST included). No authenticator code per action (asked at sign-in only, owner 14 Dec 2026). SERVER ONLY.
 */
export interface Topup {
  orderId: string;
  state: "paid" | "pending" | "abandoned";
  createdAt: string;
  paidAt: string | null;
  totalText: string;
  invoiceNumber: string | null;
  refunded: boolean;
  refundStatus: "pending" | "done" | "failed" | null;
  refundablePaise: number;
  refundableText: string;
  creditNoteNumber: string | null;
}
export interface RefundDone {
  status: "done" | "pending";
  refundText: string;
  creditNoteNumber: string | null;
  replayed: boolean;
}

const STATES = ["paid", "pending", "abandoned"] as const;
const REFUND = ["pending", "done", "failed"] as const;
const enc = encodeURIComponent;
const ORDER = /^[A-Za-z0-9_.:-]{3,100}$/;
const bad = (what: string): never => {
  throw new ApiContractError(`Unexpected ${what} in an API response.`);
};
const oneOf = <T extends string>(v: unknown, all: readonly T[], what: string): T => (typeof v === "string" && (all as readonly string[]).includes(v) ? (v as T) : bad(what));
const maybeStr = (v: unknown, what: string, max: number): string | null => (v === null || v === undefined ? null : str(v, what, max));

export function parseTopups(json: unknown): Topup[] {
  const o = rec(json, "topups");
  return list(o.items, "items", 100).map((x) => {
    const r = rec(x, "topup");
    const orderId = str(r.order_id, "order_id", 100);
    if (!ORDER.test(orderId)) bad("order_id");
    return {
      orderId,
      state: oneOf(r.state, STATES, "state"),
      createdAt: str(r.created_at, "created_at", 40),
      paidAt: maybeStr(r.paid_at, "paid_at", 40),
      totalText: str(r.total_text, "total_text", 40),
      invoiceNumber: maybeStr(r.invoice_number, "invoice_number", 40),
      refunded: bool(r.refunded, "refunded"),
      refundStatus: r.refund_status === null || r.refund_status === undefined ? null : oneOf(r.refund_status, REFUND, "refund_status"),
      refundablePaise: int(r.refundable_paise, "refundable_paise"),
      refundableText: str(r.refundable_text, "refundable_text", 40),
      creditNoteNumber: maybeStr(r.credit_note_number, "credit_note_number", 40),
    };
  });
}

export function parseRefund(json: unknown): RefundDone {
  const o = rec(json, "refund");
  return { status: oneOf(o.status, ["done", "pending"] as const, "status"), refundText: str(o.refund_text, "refund_text", 40), creditNoteNumber: maybeStr(o.credit_note_number, "credit_note_number", 40), replayed: o.replayed === true };
}

/** May this top-up be refunded now? Paid, something left to send back, and no refund waiting at the bank (a failed one may be tried again). */
export const canRefund = (t: Topup): boolean => t.state === "paid" && t.refundablePaise > 0 && t.refundStatus !== "pending" && t.refundStatus !== "done";

/** The sample the console's mock shows (STAFF_CONSOLE=mock): the ₹118 practice top-up, one already refunded, one waiting at the bank. */
export function sampleTopupsJson(now: Date = new Date()): Record<string, unknown> {
  const at = (d: number) => new Date(now.getTime() - d * 86_400_000).toISOString();
  return {
    items: [
      { order_id: "cf_sample_118", state: "paid", created_at: at(1), paid_at: at(1), total_paise: 11800, total_text: "₹118", added_paise: 10000, invoice_number: "S19-2627-000118", refunded: false, refund_status: null, unused_paise: 10000, refundable_paise: 11800, refundable_text: "₹118", credit_note_number: null },
      { order_id: "cf_sample_590", state: "paid", created_at: at(6), paid_at: at(6), total_paise: 59000, total_text: "₹590", added_paise: 50000, invoice_number: "S19-2627-000090", refunded: false, refund_status: "pending", unused_paise: 0, refundable_paise: 0, refundable_text: "₹0", credit_note_number: null },
      { order_id: "cf_sample_1180", state: "paid", created_at: at(20), paid_at: at(20), total_paise: 118000, total_text: "₹1,180", added_paise: 100000, invoice_number: "S19-2627-000041", refunded: true, refund_status: "done", unused_paise: 0, refundable_paise: 0, refundable_text: "₹0", credit_note_number: "C19-2627-000007" },
    ],
  };
}

export async function readTopups(role: StaffRole, tenantId: string): Promise<Result<Topup[]>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseTopups(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/topups?limit=20`, t)), "topups");
  }
  return attempt(async () => {
    if (role !== "owner" && role !== "finance") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseTopups(sampleTopupsJson());
  }, "topups");
}

export async function apiRefund(token: string, tenantId: string, orderId: string, b: { code: string; text: string; key: string }): Promise<RefundDone> {
  return parseRefund(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/topups/${enc(orderId)}/refund`, token, { method: "POST", body: JSON.stringify({ reason_code: b.code, reason_text: b.text, idempotency_key: b.key }) }));
}
