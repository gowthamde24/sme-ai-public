import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { type Statement, parseStatement } from "@/lib/api/credits";
import { rec, str } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { apiInvoices } from "./api";
import { registerJson } from "./invoice-fixtures";
import { type InvoiceRow, parseRegister } from "./invoices";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * The Money panel of one business (planner's P0 item 2, 13 Dec 2026; the routes exist: docs/contracts/admin-console.md phase 2): its wallet statement (owner, support, finance; the same shape as the Owner's own), its invoices
 * this year (the register filtered by the business's name) with Resend and Credit note, and Take back credits (owner, finance: ₹1 to ₹3,000, typed twice, a reason in words, one key per press).
 * No authenticator code per action (asked at sign-in only, owner 14 Dec 2026). SERVER ONLY.
 */
const enc = encodeURIComponent;
const on = () => staffConsole() === "on";

export async function readStatement(role: StaffRole, tenantId: string, before: string | null): Promise<Result<Statement>> {
  if (on()) {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseStatement(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/statement?limit=50${before ? `&before=${enc(before)}` : ""}`, t)), "statement");
  }
  return attempt(async () => {
    if (role === "viewer") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    const at = (d: number) => new Date(Date.now() - d * 86_400_000).toISOString();
    return parseStatement({
      items: [
        { at: at(0.2), kind: "usage", label: "Calls today", amount_paise: -2500, amount_text: "−₹25", balance_after_text: "₹40", invoice_number: null },
        { at: at(3), kind: "credit", label: "Top-up", amount_paise: 100000, amount_text: "₹1,000", balance_after_text: "₹1,065", invoice_number: "S19-2627-000101" },
        { at: at(9), kind: "credit", label: "Goodwill credit from Stack19", amount_paise: 10000, amount_text: "₹100", balance_after_text: "₹65", invoice_number: null },
      ],
      has_more: false,
      next_before: null,
      balance_text: "₹40",
    });
  }, "statement");
}

/** This business's invoices only: the register is searched by its name, then cut to its id (another business may share the words). */
export async function readBusinessInvoices(role: StaffRole, tenantId: string, name: string, today: string): Promise<Result<InvoiceRow[]>> {
  const from = `${Number(today.slice(0, 4)) - 1}${today.slice(4)}`;
  if (on()) {
    const t = (await requireUser()).accessToken;
    return attempt(async () => (await apiInvoices(t, { from, to: today, kind: null, q: name.slice(0, 80), cursor: null })).items.filter((r) => r.tenantId === tenantId), "money-invoices");
  }
  return attempt(async () => {
    if (role === "support" || role === "viewer") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseRegister(registerJson({ from, to: today, kind: null, q: "" })).items.slice(0, 3).map((r) => ({ ...r, tenantId }));
  }, "money-invoices");
}

export async function apiDebit(token: string, tenantId: string, b: { amountPaise: number; confirmPaise: number; code: string; text: string; key: string }) {
  const got = rec(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/wallet-debit`, token, { method: "POST", body: JSON.stringify({ amount_paise: b.amountPaise, confirm_paise: b.confirmPaise, reason_code: b.code, reason_text: b.text, idempotency_key: b.key }) }), "debit");
  return { debitedText: str(got.debited_text, "debited_text", 40), balanceText: str(got.balance_text, "balance_text", 40) };
}
export async function apiResend(token: string, tenantId: string, number: string, code: string, text: string) {
  const got = rec(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/invoices/${enc(number)}/resend`, token, { method: "POST", body: JSON.stringify({ reason_code: code, reason_text: text }) }), "resend");
  return { toHint: str(got.to_hint, "to_hint", 200) };
}
