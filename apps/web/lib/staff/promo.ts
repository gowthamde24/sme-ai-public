import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, list, oneOf, optIso, optStr, rec, str, uuid } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * Promo codes in the staff console (owner, 14 Dec 2026: codes are managed ONLY here, as professional companies do; C1's docs/contracts/promo-codes.md): `GET /v1/admin/promo-codes` (owner, support; finance reads),
 * `POST /v1/admin/promo-codes` (create: one audit row), `POST /v1/admin/promo-codes/{code}/status` (pause / resume, with a reason), `GET .../{code}/redemptions`. A code gives FREE CREDIT (spent first, never refunded,
 * no invoice). No authenticator code per action (asked at sign-in only). Customers never see or list codes: they only type one. SERVER ONLY.
 */
export type PromoStatus = "active" | "paused";
export type PromoCode = {
  code: string;
  creditPaise: number;
  creditDays: number | null;
  validFrom: string | null;
  validUntil: string | null;
  maxRedemptions: number;
  redeemedCount: number;
  lockedToBusiness: boolean;
  lockedToEmail: boolean;
  note: string | null;
  status: PromoStatus;
  createdAt: string | null;
};
/** What a staff member sees as a code's state: paused, not started, expired, used up, or active. */
export type PromoState = "active" | "paused" | "not_started" | "expired" | "used_up";
export const PROMO_FILTERS = ["all", "active", "paused", "expired", "used_up"] as const;
export type PromoFilter = (typeof PROMO_FILTERS)[number];

const CODE = /^[A-Z0-9]{4,20}$/;
export const isCode = (v: unknown): v is string => typeof v === "string" && CODE.test(v);

export function parsePromo(raw: unknown): PromoCode {
  const o = rec(raw, "promo code");
  const code = str(o.code, "code", 20);
  if (!CODE.test(code)) throw new ApiRequestError(502, "bad_shape", "Unexpected code in a staff console response.");
  return {
    code,
    creditPaise: int(o.credit_paise, "credit_paise"),
    creditDays: o.credit_days === null || o.credit_days === undefined ? null : int(o.credit_days, "credit_days"),
    validFrom: optIso(o.valid_from, "valid_from"),
    validUntil: optIso(o.valid_until, "valid_until"),
    maxRedemptions: int(o.max_redemptions, "max_redemptions"),
    redeemedCount: int(o.redeemed_count, "redeemed_count"),
    lockedToBusiness: o.locked_to_business === true || (typeof o.locked_to_business === "string" && o.locked_to_business !== ""),
    lockedToEmail: o.locked_to_email === true || (typeof o.locked_to_email === "string" && o.locked_to_email !== ""),
    note: optStr(o.note, "note", 300),
    status: oneOf(o.status, ["active", "paused"] as const, "status"),
    createdAt: optIso(o.created_at, "created_at"),
  };
}
export const parsePromoList = (raw: unknown): PromoCode[] => list(rec(raw, "promo codes").items, "promo codes", 2000).map(parsePromo);

export type Redemption = { tenantId: string; business: string; creditPaise: number; redeemedAt: string };
export function parseRedemptions(raw: unknown): Redemption[] {
  return list(rec(raw, "redemptions").items, "redemptions", 5000).map((r) => {
    const x = rec(r, "redemption");
    return { tenantId: uuid(x.tenant_id, "tenant_id"), business: str(x.business, "business", 200), creditPaise: int(x.credit_paise, "credit_paise"), redeemedAt: optIso(x.redeemed_at, "redeemed_at") ?? "" };
  });
}

export function promoState(p: PromoCode, now: number = Date.now()): PromoState {
  if (p.status === "paused") return "paused";
  if (p.validFrom && Date.parse(p.validFrom) > now) return "not_started";
  if (p.validUntil && Date.parse(p.validUntil) < now) return "expired";
  if (p.redeemedCount >= p.maxRedemptions) return "used_up";
  return "active";
}
export function filterPromos(items: readonly PromoCode[], filter: PromoFilter, q: string, now: number = Date.now()): PromoCode[] {
  const needle = q.trim().toUpperCase();
  return items.filter((p) => (filter === "all" || promoState(p, now) === filter) && (needle === "" || p.code.includes(needle) || (p.note ?? "").toUpperCase().includes(needle)));
}

export function samplePromoJson() {
  return {
    items: [
      { code: "REEL50", credit_paise: 5000, credit_days: null, valid_from: null, valid_until: "2027-03-31T18:29:59Z", max_redemptions: 500, redeemed_count: 37, locked_to_business: false, locked_to_email: false, note: "Instagram reel, December", status: "active", created_at: "2026-12-14T09:00:00Z" },
      { code: "FAIR2026", credit_paise: 10000, credit_days: 90, valid_from: null, valid_until: "2026-12-01T18:29:59Z", max_redemptions: 100, redeemed_count: 12, locked_to_business: false, locked_to_email: false, note: "Trade fair stall", status: "active", created_at: "2026-11-20T09:00:00Z" },
      { code: "FRIENDRAVI", credit_paise: 20000, credit_days: null, valid_from: null, valid_until: null, max_redemptions: 1, redeemed_count: 0, locked_to_business: false, locked_to_email: true, note: "A friend of the owner", status: "paused", created_at: "2026-12-10T09:00:00Z" },
    ],
  };
}
export const sampleRedemptionsJson = (code: string) => ({ code, items: [{ tenant_id: "00000000-0000-4000-8000-000000000002", business: "Sample Salon", credit_paise: 5000, redeemed_at: "2026-12-14T10:30:00Z" }] });

const canRead = (role: StaffRole) => role === "owner" || role === "support" || role === "finance";
export const canWritePromo = (role: StaffRole) => role === "owner" || role === "support";

export async function readPromos(role: StaffRole): Promise<Result<PromoCode[]>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parsePromoList(await apiRequest("/v1/admin/promo-codes", t)), "promo");
  }
  return attempt(async () => {
    if (!canRead(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parsePromoList(samplePromoJson());
  }, "promo");
}

export async function readRedemptions(role: StaffRole, code: string): Promise<Result<Redemption[]>> {
  if (!isCode(code)) return { ok: false, failure: "not_found" };
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseRedemptions(await apiRequest(`/v1/admin/promo-codes/${code}/redemptions`, t)), "promo");
  }
  return attempt(async () => {
    if (!canRead(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseRedemptions(sampleRedemptionsJson(code));
  }, "promo");
}

/** The create form, checked here as the API checks it again. */
export type PromoDraft = { code: string | null; creditRupees: number; creditDays: number | null; validUntil: string | null; maxRedemptions: number; lockEmail: string | null; note: string };
export const PROMO_OUTCOMES = ["created", "paused", "resumed", "invalid", "exists", "already", "not_allowed", "failed", "signed_out"] as const;
export type PromoOutcome = (typeof PROMO_OUTCOMES)[number];

export function readDraft(form: FormData): PromoDraft | null {
  const text = (k: string) => String(form.get(k) ?? "").trim();
  const code = text("code").toUpperCase().replace(/\s+/g, "");
  const credit = Number(text("credit"));
  const max = Number(text("max") || "1");
  const days = text("days") === "" ? null : Number(text("days"));
  const until = text("until");
  const email = text("email");
  const note = text("note");
  if (code !== "" && !CODE.test(code)) return null;
  if (!Number.isInteger(credit) || credit < 1 || credit > 50_000) return null;
  if (!Number.isInteger(max) || max < 1 || max > 1_000_000) return null;
  if (days !== null && (!Number.isInteger(days) || days < 1 || days > 3650)) return null;
  if (until !== "" && !/^\d{4}-\d{2}-\d{2}$/.test(until)) return null;
  if (email !== "" && !/^[^\s@]+@[^\s@]+\.[A-Za-z]{2,}$/.test(email)) return null;
  if (note.length < 3 || note.length > 300) return null;
  return { code: code || null, creditRupees: credit, creditDays: days, validUntil: until ? `${until}T18:29:59Z` : null, maxRedemptions: max, lockEmail: email || null, note };
}

const outcomeOf = (error: unknown): PromoOutcome => {
  if (error instanceof ApiRequestError) {
    if (error.status === 401) return "signed_out";
    if (error.status === 403) return "not_allowed";
    if (error.code === "promo_exists") return "exists";
    if (error.status === 409) return "already";
    if (error.status === 422) return "invalid";
  }
  return "failed";
};

export async function createPromo(role: StaffRole, d: PromoDraft): Promise<PromoOutcome> {
  if (!canWritePromo(role)) return "not_allowed";
  if (staffConsole() !== "on") return "created"; // the made-up console: nothing is sent
  const t = (await requireUser()).accessToken;
  const body = { ...(d.code ? { code: d.code } : {}), credit_rupees: d.creditRupees, ...(d.creditDays ? { credit_days: d.creditDays } : {}), ...(d.validUntil ? { valid_until: d.validUntil } : {}), max_redemptions: d.maxRedemptions, ...(d.lockEmail ? { lock_email: d.lockEmail } : {}), note: d.note };
  try {
    await apiRequest("/v1/admin/promo-codes", t, { method: "POST", body: JSON.stringify(body) });
    return "created";
  } catch (error) {
    return outcomeOf(error);
  }
}

export async function setPromoStatus(role: StaffRole, code: string, status: PromoStatus, reason: string): Promise<PromoOutcome> {
  if (!canWritePromo(role)) return "not_allowed";
  if (!isCode(code) || reason.trim().length < 3) return "invalid";
  if (staffConsole() !== "on") return status === "paused" ? "paused" : "resumed";
  const t = (await requireUser()).accessToken;
  try {
    await apiRequest(`/v1/admin/promo-codes/${code}/status`, t, { method: "POST", body: JSON.stringify({ status, reason_code: "other", reason_text: reason.trim().slice(0, 300) }) });
    return status === "paused" ? "paused" : "resumed";
  } catch (error) {
    return outcomeOf(error);
  }
}
