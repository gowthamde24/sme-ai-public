import { ApiAuthError, ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseBillingBalance, type BillingBalance } from "../billing-v6/balance";
import { bool, int, isRec, optStr, readRows, rec, str } from "./shape";

/**
 * Credits top-up through Razorpay (C1's docs/contracts/credits-topup.md, 24 Nov 2026; API flag PRICING_V2, 404 while off). SERVER ONLY, with the person's own token. Money is in whole paise; the texts of the API ("₹1,000") are shown as sent (they are made from the
 * paise by the server). Every refusal is a closed word drawn by the screen (`cr.err.*`).
 *   GET  /credits/topup-options    GET /credits/topups    GET /credits/statement    GET /gst-invoices/{number}    GET /balance (low)
 *   POST /credits/topups {amount_rupees}   POST /credits/topups/{order}/confirm {payment_id, signature}   POST /credits/topups/{order}/failed {reason}
 */
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/billing`;
};
const text = (v: unknown, what: string): string => str(v, what, 60);

export type Preset = { addedPaise: number; gstPaise: number; totalPaise: number; addedText: string; gstText: string; totalText: string };
export type TopupOptions = { gstPercent: number; presets: Preset[]; customMin: number; customMax: number; mode: "test" | "fake" | "live"; checkoutReady: boolean };
export function parseOptions(json: unknown): TopupOptions {
  const x = rec(json, "options");
  const mode = x.mode === "live" || x.mode === "fake" ? x.mode : "test";
  return {
    gstPercent: int(x.gst_percent, "gst_percent", 0, 50),
    presets: readRows(x.presets, "presets", (r) => {
      const p = rec(r, "preset");
      return { addedPaise: int(p.added_paise, "added", 100, 10_000_000_00), gstPaise: int(p.gst_paise, "gst", 0, 10_000_000_00), totalPaise: int(p.total_paise, "total", 100, 10_000_000_00), addedText: text(p.added_text, "added_text"), gstText: text(p.gst_text, "gst_text"), totalText: text(p.total_text, "total_text") };
    }, 8),
    customMin: int(x.custom_min_rupees, "custom_min", 1, 1_000_000),
    customMax: int(x.custom_max_rupees, "custom_max", 1, 10_000_000),
    mode,
    checkoutReady: bool(x.checkout_ready, "checkout_ready"),
  };
}
/** `provider` and `paymentSessionId` (C1, docs/contracts/billing-cashfree.md): with Cashfree the order carries a payment session instead of a public key. */
export type Order = { mode: "test" | "fake" | "live"; provider: "razorpay" | "cashfree" | "fake"; paymentSessionId: string | null; orderId: string; keyId: string | null; amountPaise: number; addedText: string; gstText: string; totalText: string; name: string; description: string };
export function parseOrder(json: unknown): Order {
  const x = rec(json, "order");
  return { mode: x.mode === "live" || x.mode === "fake" ? x.mode : "test", provider: x.provider === "cashfree" ? "cashfree" : x.provider === "fake" ? "fake" : "razorpay", paymentSessionId: typeof x.payment_session_id === "string" && x.payment_session_id.length > 0 && x.payment_session_id.length <= 400 ? x.payment_session_id : null, orderId: str(x.order_id, "order_id", 80), keyId: typeof x.key_id === "string" && x.key_id.length <= 80 ? x.key_id : null, amountPaise: int(x.amount_paise, "amount_paise", 100, 10_000_000_00), addedText: text(x.added_text, "added_text"), gstText: text(x.gst_text, "gst_text"), totalText: text(x.total_text, "total_text"), name: str(x.name, "name", 80), description: str(x.description, "description", 120) };
}
export type Topup = { orderId: string; state: "pending" | "paid" | "failed" | "abandoned"; addedText: string; totalText: string; failureText: string | null; createdAt: string; paidAt: string | null; invoiceNumber: string | null; refunded: boolean };
const STATES = ["pending", "paid", "failed", "abandoned"] as const;
export function parseTopups(json: unknown): Topup[] {
  return readRows(rec(json, "topups").items, "items", (r) => {
    const x = rec(r, "topup");
    const state = (STATES as readonly string[]).includes(x.state as string) ? (x.state as Topup["state"]) : null;
    if (!state) throw new ApiContractError("state");
    return { orderId: str(x.order_id, "order_id", 80), state, addedText: text(x.added_text, "added_text"), totalText: text(x.total_text, "total_text"), failureText: optStr(x.failure_text, "failure_text", 200), createdAt: str(x.created_at, "created_at", 40), paidAt: optStr(x.paid_at, "paid_at", 40), invoiceNumber: optStr(x.invoice_number, "invoice_number", 20), refunded: x.refunded === true };
  }, 50);
}
export type StatementItem = { at: string; kind: "credit" | "usage" | "refund" | "expiry"; label: string; amountPaise: number; amountText: string; balanceAfterText: string; invoiceNumber: string | null; /** automatic WhatsApp replies (`ref`): how many the line is for, or "back" = one was not delivered and is paid back; worded in the person's language */ replies?: number | "back" };
/** `openingText` / `closingText`: the balance at the start and the end of the period (C1: the closing line equals the balance when no `to` is given); null when the API does not send them. */
export type Statement = { items: StatementItem[]; hasMore: boolean; nextBefore: string | null; balanceText: string; openingText: string | null; closingText: string | null };
/** A period of the statement: two real dates (India time, both days included), `from` not after `to`. */
export type StatementRange = { from: string; to: string };
/** A date typed as YYYY-MM-DD that is a real calendar day. */
export const isDay = (v: unknown): v is string => {
  if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
  const at = new Date(`${v}T00:00:00Z`);
  return !Number.isNaN(at.getTime()) && at.toISOString().startsWith(v);
};
export const rangeOf = (from: unknown, to: unknown): StatementRange | null => (isDay(from) && isDay(to) && from <= to ? { from, to } : null);
const KINDS = ["credit", "usage", "refund", "expiry"] as const;
/** `auto_replies:<day>:<how many>` or `reply:<id>` (docs/contracts/reply-price.md); any other line keeps the API's own label. */
function repliesOf(ref: unknown): Pick<StatementItem, "replies"> {
  if (typeof ref !== "string") return {};
  const n = /^auto_replies:[^:]{1,40}:(\d{1,7})$/.exec(ref);
  return n ? { replies: Number(n[1]) } : /^reply:.+/.test(ref) ? { replies: "back" } : {};
}
export function parseStatement(json: unknown): Statement {
  const x = rec(json, "statement");
  return {
    items: readRows(x.items, "items", (r) => {
      const i = rec(r, "item");
      const kind = (KINDS as readonly string[]).includes(i.kind as string) ? (i.kind as StatementItem["kind"]) : "credit";
      return { at: str(i.at, "at", 40), kind, label: str(i.label, "label", 160), amountPaise: int(i.amount_paise, "amount_paise", -10_000_000_00, 10_000_000_00), amountText: text(i.amount_text, "amount_text"), balanceAfterText: text(i.balance_after_text, "balance_after_text"), invoiceNumber: optStr(i.invoice_number, "invoice_number", 20), ...repliesOf(i.ref) };
    }, 100),
    hasMore: x.has_more === true,
    nextBefore: optStr(x.next_before, "next_before", 80),
    balanceText: typeof x.balance_text === "string" ? x.balance_text.slice(0, 60) : "",
    openingText: typeof x.opening_text === "string" && x.opening_text ? x.opening_text.slice(0, 60) : null,
    closingText: typeof x.closing_text === "string" && x.closing_text ? x.closing_text.slice(0, 60) : null,
  };
}
export type Invoice = { number: string; kind: string; issuedAt: string; description: string; subtotalText: string; gstText: string; totalText: string; gstPercent: number | null; split: "cgst_sgst" | "igst" | null; buyerName: string | null; buyerGstin: string | null; sellerName: string | null; sellerGstin: string | null; draft: boolean; lines: { label: string; text: string }[];
  /** the fields of a proper tax invoice (C1 adds them; each is optional and left out of the sheet when the API does not send it) */
  totalPaise: number | null; reverseCharge: boolean | null; againstNumber: string | null; sellerAddress: string | null; sellerSac: string | null; sellerPan: string | null; sellerEmail: string | null; sellerState: string | null; buyerAddress: string | null; buyerState: string | null; buyerStateCode: string | null; placeOfSupply: string | null; paymentMethod: string | null; paymentReference: string | null; paidAt: string | null; status: string | null; cgstText: string | null; sgstText: string | null; igstText: string | null };
export function parseInvoice(json: unknown): Invoice {
  const x = rec(json, "invoice");
  const t = (k: string): string => (typeof x[k] === "string" ? (x[k] as string).slice(0, 80) : "");
  const opt = (k: string, max: number): string | null => (typeof x[k] === "string" && (x[k] as string).trim() !== "" ? (x[k] as string).trim().slice(0, max) : null);
  const split = x.tax_split === "cgst_sgst" || x.tax_split === "igst" ? x.tax_split : null;
  const lines: { label: string; text: string }[] = [];
  if (split === "cgst_sgst") lines.push({ label: "CGST 9%", text: t("cgst_text") }, { label: "SGST 9%", text: t("sgst_text") });
  else if (split === "igst") lines.push({ label: "IGST 18%", text: t("igst_text") });
  return { number: str(x.number, "number", 20), kind: t("kind"), issuedAt: str(x.issued_at, "issued_at", 40), description: t("description"), subtotalText: t("subtotal_text"), gstText: t("gst_text"), totalText: t("total_text"), gstPercent: typeof x.gst_percent === "number" ? x.gst_percent : null, split, buyerName: t("buyer_name") || null, buyerGstin: t("buyer_gstin") || null, sellerName: t("seller_name") || null, sellerGstin: t("seller_gstin") || null, draft: x.seller_details_missing === true, lines,
    totalPaise: typeof x.total_paise === "number" && Number.isSafeInteger(x.total_paise) && x.total_paise >= 0 ? x.total_paise : null, reverseCharge: typeof x.reverse_charge === "boolean" ? x.reverse_charge : null, againstNumber: opt("against_number", 20), sellerAddress: opt("seller_address", 300), sellerSac: opt("seller_sac", 20), sellerPan: opt("seller_pan", 20), sellerEmail: opt("seller_email", 120), sellerState: opt("seller_state", 60), buyerAddress: opt("buyer_address", 300), buyerState: opt("buyer_state", 60), buyerStateCode: opt("buyer_state_code", 4), placeOfSupply: opt("place_of_supply", 80), paymentMethod: opt("payment_method", 60), paymentReference: opt("payment_reference", 120), paidAt: opt("paid_at", 40), status: opt("status", 20), cgstText: opt("cgst_text", 40), sgstText: opt("sgst_text", 40), igstText: opt("igst_text", 40) };
}

export const REASONS = ["topup_amount_invalid", "forbidden", "mfa_required", "unavailable"] as const;
export type CreditsFail = { ok: false; error: "amount" | "phone" | "forbidden" | "mfa" | "billing_state" | "not_open" | "plan_not_offered" | "unavailable" };
export function failOf(error: unknown): CreditsFail {
  if (error instanceof ApiAuthError) throw error;
  if (error instanceof ApiRequestError) {
    const w = error.code === "mfa_required" ? "mfa_required" : (error.reason ?? error.code);
    // a plan that is no longer sold (PAY_PER_USE_ONLY, #1399: 422) is not an amount error
    if (w === "plan_not_offered") return { ok: false, error: "plan_not_offered" };
    if (w === "topup_amount_invalid" || error.status === 422) return { ok: false, error: "amount" };
    if (w === "mfa_required") return { ok: false, error: "mfa" };
    if (w === "billing_state_required") return { ok: false, error: "billing_state" }; // 409: no GSTIN and no chosen state yet; nothing was asked of the payment provider
    if (w === "seller_details_missing") return { ok: false, error: "not_open" }; // 409: the invoice seller's details are not filled in yet; nothing was asked of the payment provider
    if (error.status === 403) return { ok: false, error: "forbidden" };
  }
  return { ok: false, error: "unavailable" };
}

export const getOptions = async (token: string, t: string): Promise<TopupOptions> => parseOptions(await apiRequest(`${base(t)}/credits/topup-options`, token));
/** `payerPhone`: the payer's own mobile for the payment page (10 digits, optional; C1's #1494 passes it on and stores nothing). */
export const createOrder = async (token: string, t: string, amountRupees: number, payerPhone = ""): Promise<Order> => parseOrder(await apiRequest(`${base(t)}/credits/topups`, token, { method: "POST", body: JSON.stringify({ amount_rupees: amountRupees, ...(payerPhone ? { payer_phone: payerPhone } : {}) }) }));
export async function confirmOrder(token: string, t: string, orderId: string, paymentId: string, signature: string): Promise<{ addedText: string }> {
  const x = rec(await apiRequest(`${base(t)}/credits/topups/${encodeURIComponent(orderId)}/confirm`, token, { method: "POST", body: JSON.stringify({ payment_id: paymentId, signature }) }), "confirm");
  return { addedText: typeof x.added_text === "string" ? x.added_text.slice(0, 60) : "" };
}
export async function failOrder(token: string, t: string, orderId: string, reason: "failed" | "dismissed" | "cancelled"): Promise<void> {
  await apiRequest(`${base(t)}/credits/topups/${encodeURIComponent(orderId)}/failed`, token, { method: "POST", body: JSON.stringify({ reason }) });
}
export const listTopups = async (token: string, t: string): Promise<Topup[]> => parseTopups(await apiRequest(`${base(t)}/credits/topups?limit=20`, token));
export async function getStatement(token: string, t: string, before: string | null, range: StatementRange | null = null): Promise<Statement> {
  const q = new URLSearchParams({ limit: "20" });
  if (range) {
    q.set("from", range.from);
    q.set("to", range.to);
  }
  if (before) q.set("before", before);
  return parseStatement(await apiRequest(`${base(t)}/credits/statement?${q.toString()}`, token));
}
export async function getInvoice(token: string, t: string, number: string): Promise<Invoice> {
  if (!/^[A-Z0-9-]{5,20}$/.test(number)) throw new ApiContractError("invoice number");
  return parseInvoice(await apiRequest(`${base(t)}/gst-invoices/${number}`, token));
}
/**
 * The balance, and what is owed when the wallet ran past zero (C1's docs/contracts/call-billing.md: an inbound call is answered up to a small floor and the shortfall is a debt the next top-up pays first). C1 (26 Nov) does NOT expose the debt yet: `balance_paise` never goes below 0, so
 * nothing is read from it. The line is drawn only when the balance answer carries `owed_paise` (a whole number above 0, which C1 offered to add); until then it never shows. A balance the page cannot read is null (never invented).
 */
export type Balance = { balance: BillingBalance | null; debtPaise: number | null };
export function parseBalanceAndDebt(json: unknown): Balance {
  const x = isRec(json) ? json : {};
  const owed = typeof x.owed_paise === "number" && Number.isSafeInteger(x.owed_paise) && x.owed_paise > 0 ? x.owed_paise : null;
  return { balance: parseBillingBalance(json), debtPaise: owed };
}
export const getBalance = async (token: string, t: string): Promise<Balance> => parseBalanceAndDebt(await apiRequest(`${base(t)}/balance`, token));

/**
 * A plan purchase or change (pricing v2, docs/contracts/pricing-v2.md; Cashfree: billing-cashfree.md): `POST /billing/orders {purpose: "plan_change", plan_id, interval: "monthly"}` answers the order the browser pays; the same confirm and checkout code as a top-up.
 * `mode` is read when the API sends it (Cashfree sandbox while "test"); without it the order is a test one.
 */
export function parsePlanOrder(json: unknown, planName: string): Order {
  const x = rec(json, "plan order");
  const total = int(x.total_paise ?? x.amount_paise, "total_paise", 100, 10_000_000_00);
  return { mode: x.mode === "live" || x.mode === "fake" ? x.mode : "test", provider: x.provider === "cashfree" ? "cashfree" : x.provider === "fake" ? "fake" : "razorpay", paymentSessionId: typeof x.payment_session_id === "string" && x.payment_session_id.length > 0 && x.payment_session_id.length <= 400 ? x.payment_session_id : null, orderId: str(x.order_id, "order_id", 80), keyId: typeof x.key_id === "string" && x.key_id.length <= 80 ? x.key_id : null, amountPaise: total, addedText: text(x.amount_text ?? x.total_text, "amount_text"), gstText: text(x.gst_text ?? "", "gst_text"), totalText: text(x.total_text, "total_text"), name: "Stack19", description: planName };
}
export async function createPlanOrder(token: string, t: string, planId: string, planName: string): Promise<Order> {
  return parsePlanOrder(await apiRequest(`${base(t)}/orders`, token, { method: "POST", body: JSON.stringify({ purpose: "plan_change", plan_id: planId, interval: "monthly" }) }), planName);
}
export async function confirmPlanOrder(token: string, t: string, orderId: string, paymentId: string, signature: string): Promise<void> {
  await apiRequest(`${base(t)}/orders/${encodeURIComponent(orderId)}/confirm`, token, { method: "POST", body: JSON.stringify({ payment_id: paymentId, signature }) });
}
/**
 * The FIRST plan (or a new one after a cancelled one; C1's docs/contracts/billing-cashfree.md): `POST /subscription-checkout` makes what the browser pays (nothing is charged yet), then `POST /subscribe`
 * with the checkout's reference starts the plan only when the provider says it is paid. A running plan is CHANGED with an order instead (`createPlanOrder`).
 */
export function parseFirstPlanOrder(json: unknown, planName: string): Order {
  const x = rec(json, "subscription checkout");
  const provider = x.provider === "cashfree" ? "cashfree" : x.provider === "fake" ? "fake" : null;
  if (provider === null) throw new ApiContractError("this checkout cannot be opened here"); // (Razorpay's subscription checkout is not built: it is never sent where plans are sold)
  const session = typeof x.payment_session_id === "string" && x.payment_session_id.length > 0 && x.payment_session_id.length <= 400 ? x.payment_session_id : null;
  if (provider === "cashfree" && session === null) throw new ApiContractError("payment_session_id");
  const amount = typeof x.amount_paise === "number" && Number.isSafeInteger(x.amount_paise) && x.amount_paise >= 0 ? x.amount_paise : 0;
  return { mode: x.mode === "live" || x.mode === "fake" ? x.mode : "test", provider, paymentSessionId: session, orderId: provider === "fake" ? "fake" : str(x.order_id, "order_id", 80), keyId: null, amountPaise: amount, addedText: text(x.amount_text, "amount_text"), gstText: text(x.gst_text ?? "", "gst_text"), totalText: text(x.total_text, "total_text"), name: "Stack19", description: planName };
}
export async function createFirstPlanOrder(token: string, t: string, planId: string, planName: string): Promise<Order> {
  return parseFirstPlanOrder(await apiRequest(`${base(t)}/subscription-checkout`, token, { method: "POST", body: JSON.stringify({ plan_id: planId, interval: "monthly" }) }), planName);
}
/** Safe to repeat with the same reference. */
export async function startPlan(token: string, t: string, planId: string, checkoutRef: string): Promise<void> {
  await apiRequest(`${base(t)}/subscribe`, token, { method: "POST", body: JSON.stringify({ plan_id: planId, interval: "monthly", checkout_ref: checkoutRef }) });
}
/**
 * `not_verified`: the provider was asked and shows no payment (402). `unchecked`: the provider could NOT be asked (503 `payment_check_unavailable`): nothing is known, so nothing is recorded as failed and paying again is not offered.
 */
export type StartFail = CreditsFail | { ok: false; error: "not_verified" | "unchecked" };

export async function cancelPlan(token: string, t: string): Promise<void> {
  await apiRequest(`${base(t)}/plan/cancel`, token, { method: "POST", body: JSON.stringify({}) });
}

/**
 * "E-mail me this invoice" (C1's invoice-and-receipt.md): `POST /billing/gst-invoices/{number}/email` mails the invoice to the signed-in person's own address (Owner, Admin; at most 3 times after the automatic one). Answers: sent (with the resends left),
 * `limit` (429 invoice_mail_limit), `unavailable` (503 mail_unavailable: the PDF download is the other way), `forbidden`, `missing` (404), or `down`.
 */
export type InvoiceMailReply = { ok: true; resendsLeft: number | null } | { ok: false; error: "limit" | "unavailable" | "forbidden" | "missing" | "down" };
export async function emailInvoice(token: string, tenantId: string, number: string): Promise<InvoiceMailReply> {
  if (!/^[A-Za-z0-9/_-]{1,40}$/.test(number) || !isCanonicalUuid(tenantId)) return { ok: false, error: "missing" };
  try {
    const json = await apiRequest(`/v1/tenants/${tenantId}/billing/gst-invoices/${encodeURIComponent(number)}/email`, token, { method: "POST" });
    const left = typeof json === "object" && json !== null && typeof (json as Record<string, unknown>).resends_left === "number" ? ((json as Record<string, unknown>).resends_left as number) : null;
    return { ok: true, resendsLeft: left !== null && Number.isSafeInteger(left) && left >= 0 && left <= 10 ? left : null };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof ApiRequestError) {
      const word = error.reason ?? error.code;
      if (word === "invoice_mail_limit" || error.status === 429) return { ok: false, error: "limit" };
      if (word === "mail_unavailable" || error.status === 503) return { ok: false, error: "unavailable" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 404) return { ok: false, error: "missing" };
    }
    return { ok: false, error: "down" };
  }
}
/** "Check my payments" (Owner): `POST /billing/orders/check` looks the workspace's open payments up at the provider and settles the paid ones. -> `{checked, settled, failed}`; null when it could not be done. */
export async function checkPayments(token: string, tenantId: string): Promise<{ checked: number; settled: number; failed: number } | null> {
  if (!isCanonicalUuid(tenantId)) return null;
  const json = await apiRequest(`/v1/tenants/${tenantId}/billing/orders/check`, token, { method: "POST" });
  if (typeof json !== "object" || json === null) return null;
  const n = (v: unknown): number => (typeof v === "number" && Number.isSafeInteger(v) && v >= 0 && v <= 100_000 ? v : 0);
  const r = json as Record<string, unknown>;
  return { checked: n(r.checked), settled: n(r.settled), failed: n(r.failed) };
}
