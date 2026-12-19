import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bad, bool, int, iso, list, oneOf, optInt, optIso, optStr, rec, str, uuid, word } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { EXPIRY_KINDS, EXPIRY_PROVIDERS, type ExpiryKind, type ExpiryProvider, type ExpiryState } from "./numbers-words";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * Staff console, "Numbers and channels" (C1's docs/contracts/admin-numbers-channels.md, 16 Dec 2026): `GET /v1/admin/telephony/stock` (the free channels and the provider balance the worker last RECORDED, the low-balance limit,
 * and VoiceLink's live figures: its wallet, channels, numbers for sale and our numbers with their dates; never an error status, `voicelink_reason` says why live figures are empty), `GET /v1/admin/provider-expiries`, and for
 * the owner `PUT /v1/admin/provider-expiries` and `POST /v1/admin/provider-expiries/{id}/remove` (a reason each, in the staff log). Read: owner, support, finance. A server without these routes answers 404: the page says
 * "Not available yet". SERVER ONLY.
 */
export type OurNumber = { display: string; type: string | null; expiresOn: string | null; daysLeft: number | null; expired: boolean; inUse: boolean };
export type TelephonyStock = {
  freeChannels: number | null;
  channelsSeenAt: string | null;
  walletInr: number | null;
  walletSeenAt: string | null;
  walletProvider: string | null;
  lowLimitInr: number;
  forSale: { mobile: number | null; landline: number | null; atLeast: boolean; seenAt: string } | null;
  voicelinkWalletInr: number | null;
  voicelinkFreeChannels: number | null;
  ourNumbers: OurNumber[];
  voicelinkReason: "not_set_up" | "unreachable" | null;
};
export type ProviderExpiry = { id: string; provider: ExpiryProvider; kind: ExpiryKind; label: string; expiresOn: string; daysLeft: number; state: ExpiryState | null };
export type ExpiryInput = { provider: ExpiryProvider; kind: ExpiryKind; label: string; expiresOn: string; reason: string };

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const day = (v: unknown, what: string): string => (typeof v === "string" && DAY.test(v) && !Number.isNaN(Date.parse(`${v}T00:00:00Z`)) ? v : bad(what));
const optDay = (v: unknown, what: string): string | null => (v == null ? null : day(v, what));
const optMoney = (v: unknown, what: string): number | null => (v == null ? null : typeof v === "number" && Number.isFinite(v) && Math.abs(v) < 1e12 ? v : bad(what));
const days = (v: unknown, what: string) => int(v, what, -100_000, 100_000);

export function parseStock(raw: unknown): TelephonyStock {
  const x = rec(raw, "telephony stock");
  const fs = x.numbers_for_sale == null ? null : rec(x.numbers_for_sale, "numbers_for_sale");
  return {
    freeChannels: optInt(x.free_channels, "free_channels", 0, 100_000),
    channelsSeenAt: optIso(x.channels_seen_at, "channels_seen_at"),
    walletInr: optMoney(x.wallet_inr, "wallet_inr"),
    walletSeenAt: optIso(x.wallet_seen_at, "wallet_seen_at"),
    walletProvider: x.wallet_provider == null ? null : word(x.wallet_provider, "wallet_provider", 40),
    lowLimitInr: int(x.low_limit_inr, "low_limit_inr", 0, 100_000_000),
    forSale: fs ? { mobile: optInt(fs.mobile, "numbers_for_sale.mobile", 0, 100_000), landline: optInt(fs.landline, "numbers_for_sale.landline", 0, 100_000), atLeast: bool(fs.at_least, "numbers_for_sale.at_least"), seenAt: iso(fs.seen_at, "numbers_for_sale.seen_at") } : null,
    voicelinkWalletInr: optMoney(x.voicelink_wallet_inr, "voicelink_wallet_inr"),
    voicelinkFreeChannels: optInt(x.voicelink_free_channels, "voicelink_free_channels", 0, 100_000),
    ourNumbers: list(x.our_numbers, "our_numbers", 500).map((r) => {
      const y = rec(r, "our number");
      return { display: str(y.display, "display", 40), type: optStr(y.type, "type", 40), expiresOn: optDay(y.expires_on, "expires_on"), daysLeft: y.days_left == null ? null : days(y.days_left, "days_left"), expired: bool(y.expired, "expired"), inUse: bool(y.in_use, "in_use") };
    }),
    voicelinkReason: x.voicelink_reason == null ? null : oneOf(x.voicelink_reason, ["not_set_up", "unreachable"] as const, "voicelink_reason"),
  };
}
export function parseExpiry(raw: unknown): ProviderExpiry {
  const y = rec(raw, "expiry");
  return { id: uuid(y.id, "id"), provider: oneOf(y.provider, EXPIRY_PROVIDERS, "provider"), kind: oneOf(y.kind, EXPIRY_KINDS, "kind"), label: str(y.label, "label", 80), expiresOn: day(y.expires_on, "expires_on"), daysLeft: days(y.days_left, "days_left"), state: y.state == null ? null : oneOf(y.state, ["ok", "warn", "soon", "past"] as const, "state") };
}
export function parseExpiries(raw: unknown): ProviderExpiry[] {
  return list(rec(raw, "provider expiries").items, "items", 500).map(parseExpiry);
}

export const canSeeNumbers = (role: StaffRole) => role === "owner" || role === "support" || role === "finance";
export const canChangeExpiries = (role: StaffRole) => role === "owner";

/** The owner's form, checked as the API checks it again: a known provider and kind, a label of 1 to 80 characters without < or >, a date (YYYY-MM-DD), a reason of 3 to 300 characters. null = not good to send. */
export function checkExpiry(v: unknown): ExpiryInput | null {
  if (typeof v !== "object" || v === null) return null;
  const x = v as Record<string, unknown>;
  const provider = EXPIRY_PROVIDERS.find((p) => p === x.provider);
  const kind = EXPIRY_KINDS.find((k) => k === x.kind);
  const label = typeof x.label === "string" ? x.label.trim() : "";
  const reason = typeof x.reason === "string" ? x.reason.trim() : "";
  const expiresOn = typeof x.expiresOn === "string" ? x.expiresOn : "";
  if (!provider || !kind || label.length < 1 || label.length > 80 || /[<>]/.test(label) || !DAY.test(expiresOn) || Number.isNaN(Date.parse(`${expiresOn}T00:00:00Z`)) || reason.length < 3 || reason.length > 300) return null;
  return { provider, kind, label, expiresOn, reason };
}

// ---- the made-up console (STAFF_CONSOLE=mock): the same readers, refusing what the API refuses; it remembers nothing ----
export function sampleStockJson(now: number = Date.now()) {
  const at = (h: number) => new Date(now + h * 3_600_000).toISOString();
  const date = (d: number) => new Date(now + d * 86_400_000).toISOString().slice(0, 10);
  return {
    free_channels: 2,
    channels_seen_at: at(-1),
    wallet_inr: 812.5,
    wallet_seen_at: at(-5),
    wallet_provider: "plivo",
    low_limit_inr: 300,
    numbers_for_sale: { mobile: 7, landline: 100, at_least: true, seen_at: at(0) },
    voicelink_wallet_inr: 4000,
    voicelink_free_channels: 5,
    our_numbers: [{ display: "+91 94294 92464", type: "Mobile", expires_on: date(15), days_left: 15, expired: false, in_use: true }],
    voicelink_reason: null,
  };
}
export function sampleExpiriesJson(now: number = Date.now()) {
  const date = (d: number) => new Date(now + d * 86_400_000).toISOString().slice(0, 10);
  return {
    items: [
      { id: "5e0c1a2b-0000-4000-8000-000000000001", provider: "voicelink", kind: "did", label: "+919429492464", expires_on: date(6), days_left: 6, state: "soon" },
      { id: "5e0c1a2b-0000-4000-8000-000000000002", provider: "voicelink", kind: "channel", label: "5 channels", expires_on: date(45), days_left: 45, state: "ok" },
    ],
  };
}

const refuse = (): never => {
  throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
};
const token = async () => (await requireUser()).accessToken;
const on = () => staffConsole() === "on";

export async function readStock(role: StaffRole): Promise<Result<TelephonyStock>> {
  if (on()) {
    const t = await token();
    return attempt(async () => parseStock(await apiRequest("/v1/admin/telephony/stock", t)), "numbers");
  }
  return attempt(async () => {
    if (!canSeeNumbers(role)) refuse();
    return parseStock(sampleStockJson());
  }, "numbers");
}

/** The businesses waiting for mobile numbers (C1's PR-12, `GET /v1/admin/telephony/stock/waiting`; owner, support, finance; no grant): newest first, at most 100; no e-mail or phone. A bad row is left out. */
export type WaitingBusiness = { tenantId: string; name: string; askedAt: string | null };
export function parseWaiting(raw: unknown): WaitingBusiness[] {
  const o = rec(raw, "waiting");
  return list(o.items, "waiting.items", 100).flatMap((r) => {
    try {
      const x = rec(r, "waiting item");
      return [{ tenantId: uuid(x.tenant_id, "waiting.tenant_id"), name: str(x.business_name, "waiting.business_name", 200), askedAt: optIso(x.asked_at, "waiting.asked_at") }];
    } catch {
      return [];
    }
  });
}
export function sampleWaitingJson() {
  return { items: [{ tenant_id: "22222222-2222-4222-8222-222222222222", business_name: "Sri Lakshmi Silks", asked_at: "2026-12-18T09:30:00Z" }] };
}
export const canTellWaiting = (role: StaffRole) => role === "owner" || role === "support";
export async function readWaiting(role: StaffRole): Promise<Result<WaitingBusiness[]>> {
  if (on()) {
    const t = await token();
    return attempt(async () => parseWaiting(await apiRequest("/v1/admin/telephony/stock/waiting", t)), "numbers");
  }
  return attempt(async () => {
    if (!canSeeNumbers(role)) refuse();
    return parseWaiting(sampleWaitingJson());
  }, "numbers");
}

export async function readExpiries(role: StaffRole): Promise<Result<ProviderExpiry[]>> {
  if (on()) {
    const t = await token();
    return attempt(async () => parseExpiries(await apiRequest("/v1/admin/provider-expiries", t)), "numbers");
  }
  return attempt(async () => {
    if (!canSeeNumbers(role)) refuse();
    return parseExpiries(sampleExpiriesJson());
  }, "numbers");
}

export async function setExpiry(role: StaffRole, input: ExpiryInput): Promise<Result<ProviderExpiry>> {
  return attempt(async () => {
    if (on()) return parseExpiry(await apiRequest("/v1/admin/provider-expiries", await token(), { method: "PUT", body: JSON.stringify({ provider: input.provider, kind: input.kind, label: input.label, expires_on: input.expiresOn, reason: input.reason }) }));
    if (!canChangeExpiries(role)) refuse();
    const left = Math.round((Date.parse(`${input.expiresOn}T00:00:00Z`) - Date.now()) / 86_400_000);
    return parseExpiry({ id: "5e0c1a2b-0000-4000-8000-000000000099", provider: input.provider, kind: input.kind, label: input.label, expires_on: input.expiresOn, days_left: left, state: left < 0 ? "past" : left <= 7 ? "soon" : left <= 14 ? "warn" : "ok" });
  }, "numbers");
}

export async function removeExpiry(role: StaffRole, id: string, reason: string): Promise<Result<{ removed: true }>> {
  return attempt(async () => {
    if (on()) {
      const o = rec(await apiRequest(`/v1/admin/provider-expiries/${encodeURIComponent(id)}/remove`, await token(), { method: "POST", body: JSON.stringify({ reason }) }), "removed");
      if (o.removed !== true) bad("removed");
      return { removed: true as const };
    }
    if (!canChangeExpiries(role)) refuse();
    if (!sampleExpiriesJson().items.some((x) => x.id === id)) throw new ApiRequestError(404, "not_found", "Not found.");
    return { removed: true as const };
  }, "numbers");
}
