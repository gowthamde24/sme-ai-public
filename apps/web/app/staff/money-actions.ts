"use server";

import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";
import { staffSource } from "@/lib/staff/load";
import { apiDebit, apiResend } from "@/lib/staff/money";
import { REASONS, wordsProblem } from "@/lib/staff/reasons";
import { type Failure, attempt } from "@/lib/staff/source";

/** The Money panel's actions (owner, finance for taking credits back; owner, support, finance for resending an invoice). Checked here again. No authenticator code per action (asked at sign-in only, owner 14 Dec 2026). */
export type MoneyOutcome = { ok: true; text: string } | { ok: false; failure: Failure | "limit" | "mail" };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const reasonOk = (code: unknown, text: unknown): text is string => typeof code === "string" && typeof text === "string" && REASONS.some((r) => r.code === code) && wordsProblem(code, text.trim()) === null && text.trim().length >= 3;

export async function debitAction(tenantId: string, form: { amountPaise: number; confirmPaise: number; code: string; text: string; key: string }): Promise<MoneyOutcome> {
  const { mock, role } = await staffSource();
  const a = form?.amountPaise;
  if (!UUID.test(tenantId) || typeof a !== "number" || !Number.isInteger(a) || a < 100 || a > 300_000 || a % 100 !== 0 || a !== form.confirmPaise || typeof form.key !== "string" || !/^[A-Za-z0-9_-]{8,64}$/.test(form.key)) return { ok: false, failure: "invalid" };
  if (!reasonOk(form.code, form.text)) return { ok: false, failure: "reason_required" };
  if (mock || staffConsole() !== "on") return role === "owner" || role === "finance" ? { ok: true, text: `Took back ₹${a / 100}. (Sample: nothing changed.)` } : { ok: false, failure: "no_access" };
  const t = (await requireUser()).accessToken;
  const got = await attempt(() => apiDebit(t, tenantId, { ...form, text: form.text.trim() }), "debit");
  return got.ok ? { ok: true, text: `Took back ${got.data.debitedText}. The balance is now ${got.data.balanceText}.` } : { ok: false, failure: got.failure };
}

export async function resendAction(tenantId: string, number: string, code: string, text: string): Promise<MoneyOutcome> {
  const { mock } = await staffSource();
  if (!UUID.test(tenantId) || typeof number !== "string" || !/^(S19|C19)-[0-9]{4}-[0-9]{6}$/.test(number)) return { ok: false, failure: "invalid" };
  if (!reasonOk(code, text)) return { ok: false, failure: "reason_required" };
  if (mock || staffConsole() !== "on") return { ok: true, text: "Sent to s***@example.test. (Sample: nothing was sent.)" };
  const t = (await requireUser()).accessToken;
  const got = await attempt(() => apiResend(t, tenantId, number, code, text.trim()), "resend");
  return got.ok ? { ok: true, text: `Sent to ${got.data.toHint}.` } : { ok: false, failure: got.failure };
}
