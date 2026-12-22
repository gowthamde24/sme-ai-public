import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bad, bool, int, rec } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { LEGAL_VERSION } from "@/lib/legal/version";
import { staffConsole } from "@/lib/screens/flag";
import { PLAN_FACTS, PUBLIC_PLANS } from "@/lib/site/plans";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * The Platform page (staff console P0 card 6, 18 Dec 2026; C1's #1572 `GET /v1/admin/platform/settings`, owner / support / finance, no log row): the platform's switches, the policy versions of the web, the API and the
 * database side by side, the charged prices next to the prices the site SHOWS (`lib/site/plans.ts`, a code release) with a warning where they differ, and the API's own allow-listed switches (names and on/off only).
 * ONE reader for the whole page (18 Dec 2026): the read-only parts AND the two switches staff may change here (the number picker and all WhatsApp sending: the staff Owner, a reason, a typed word; C1's #1573),
 * which used to sit on Numbers and channels with their own reader. Each part is read on its own and a part the API did not send is "not known", never a guess. SERVER ONLY.
 */
export type PlatformSwitches = {
  picker: { enabled: boolean; dailyCap: number; maxPerWorkspace: number | null; today: number | null } | null;
  /** all WhatsApp sending (`flags.outbox_enabled`); null = the API did not say */
  outboxOn: boolean | null;
  /** the monthly number rent for every business (`number_rent_on`); null = the API did not say. Its switch is here only: it sat on each business's page, where it read as that business's own (console walk, 21 Dec 2026) */
  numberRentOn: boolean | null;
  /** C1's PR-10, from the same `flags`: the terms gate for a new workspace, and the two switches whose change is the owner's own decision (money; deleting data after a lapse). null = not said */
  termsRequired: boolean | null;
  billingEnforced: boolean | null;
  lapseErasure: boolean | null;
  /** the plans whose allowances the Owner may set (billing.plan_overrides): id, name, included minutes now (null = none or not said) */
  plans: { id: string; name: string; minutes: number | null; onSale: boolean | null }[];
};
/** Whether a new business can take the plan: while only pay per use is sold (`api_flags.pay_per_use_only`) the others are kept for the businesses already on them. null = the API did not say. */
function onSaleOf(id: string, o: Record<string, unknown>): boolean | null {
  const only = typeof o.api_flags === "object" && o.api_flags !== null ? (o.api_flags as Record<string, unknown>).pay_per_use_only : undefined;
  return id === "payg" ? true : typeof only === "boolean" ? !only : null;
}
const PLAN_ID = /^[a-z][a-z0-9_]{1,40}$/;

export const PICKER_CAP_MIN = 1;
export const PICKER_CAP_MAX = 50;
export const canSeePlatform = (role: StaffRole) => role === "owner" || role === "support" || role === "finance";
/** Both switches are the staff Owner's only (the database's admin_picker_set and admin_outbox_set). */
export const canChangeSwitches = (role: StaffRole) => role === "owner";

const optCount = (v: unknown, what: string): number | null => (v === null || v === undefined ? null : int(v, what));

function plansOf(o: Record<string, unknown>): PlatformSwitches["plans"] {
  const prices = o.prices;
  if (typeof prices !== "object" || prices === null || !Array.isArray((prices as Record<string, unknown>).plans)) return [];
  return ((prices as Record<string, unknown>).plans as unknown[]).slice(0, 20).flatMap((p) => {
    if (typeof p !== "object" || p === null) return [];
    const x = p as Record<string, unknown>;
    if (typeof x.id !== "string" || !PLAN_ID.test(x.id)) return [];
    const minutes = typeof x.included_minutes === "number" && Number.isInteger(x.included_minutes) && x.included_minutes >= 0 ? x.included_minutes : null;
    return [{ id: x.id, name: typeof x.name === "string" && x.name.trim() !== "" ? x.name.trim().slice(0, 60) : x.id, minutes, onSale: onSaleOf(x.id, o) }];
  });
}

export function parsePlatformSwitches(json: unknown): PlatformSwitches {
  const o = rec(json, "platform settings");
  const p = o.picker === null || o.picker === undefined ? null : rec(o.picker, "picker");
  const flags = o.flags === null || o.flags === undefined ? {} : rec(o.flags, "flags");
  return {
    picker: p ? { enabled: bool(p.enabled, "picker.enabled"), dailyCap: int(p.daily_cap, "picker.daily_cap"), maxPerWorkspace: optCount(p.max_per_workspace, "picker.max_per_workspace"), today: optCount(p.today, "picker.today") } : null,
    outboxOn: typeof flags.outbox_enabled === "boolean" ? flags.outbox_enabled : null,
    numberRentOn: typeof o.number_rent_on === "boolean" ? o.number_rent_on : null,
    termsRequired: typeof flags.terms_required_for_workspace === "boolean" ? flags.terms_required_for_workspace : null,
    billingEnforced: typeof flags.billing_enforced === "boolean" ? flags.billing_enforced : null,
    lapseErasure: typeof flags.lapse_erasure === "boolean" ? flags.lapse_erasure : null,
    plans: plansOf(o),
  };
}

type Rec = Record<string, unknown>;
const isRec = (v: unknown): v is Rec => typeof v === "object" && v !== null && !Array.isArray(v);
const b = (v: unknown): boolean | null => (typeof v === "boolean" ? v : null);
const n = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const s = (v: unknown, max = 60): string | null => (typeof v === "string" && v.trim() !== "" ? v.trim().slice(0, max) : null);

export type PriceCheck = { label: string; charged: string; shown: string; same: boolean | null };
export type VersionRow = { kind: string; web: string | null; api: string | null; database: string | null; same: boolean | null };
export type PlatformView = {
  switches: { label: string; value: string; warn?: boolean }[];
  versions: VersionRow[];
  doorVersion: string | null;
  prices: PriceCheck[];
  plans: { id: string; name: string; monthly: string; minutes: string; onSale: boolean | null }[];
  apiFlags: { name: string; value: string }[];
  /** the picker and all WhatsApp sending, for the switch buttons (PlatformSwitches) */
  controls: PlatformSwitches;
};

const rupees = (paise: number | null): string => (paise === null ? "not known" : `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`);
const yesNo = (v: boolean | null, yes: string, no: string): string => (v === null ? "not known" : v ? yes : no);

export function parsePlatform(json: unknown): PlatformView {
  const o: Rec = isRec(json) ? json : {};
  const outbound = isRec(o.outbound) ? o.outbound : null;
  const signup = isRec(o.signup) ? o.signup : null;
  const prices = isRec(o.prices) ? o.prices : {};
  const ps = isRec(prices.settings) ? prices.settings : null;
  const versions = isRec(o.versions) ? o.versions : {};
  const switches: PlatformView["switches"] = [
    { label: "Sign-ups", value: yesNo(signup ? b(signup.open) : null, "Open", "Closed") },
    { label: "Phone needed to sign up", value: yesNo(signup ? b(signup.phone_required) : null, "Yes", "No") },
    { label: "Outgoing calls (staff pause)", value: outbound ? `${yesNo(b(outbound.paused), "PAUSED", "Not paused")} · ${n(outbound.daily_cap_default) ?? "no"} calls per business per day` : "not known", warn: outbound ? b(outbound.paused) === true : false },
    { label: "Monthly number rent", value: yesNo(b(o.number_rent_on), "Charged", "Not charged") },
  ];
  const versionRows: VersionRow[] = ["terms", "privacy"].map((kind) => {
    const v = isRec(versions[kind]) ? (versions[kind] as Rec) : {};
    const api = s(v.api, 30);
    const database = s(v.database, 30) ?? (signup ? s(signup[`${kind}_version`], 30) : null);
    const all = [LEGAL_VERSION, api, database];
    return { kind, web: LEGAL_VERSION, api, database, same: all.includes(null) ? null : all.every((x) => x === LEGAL_VERSION) };
  });
  const check = (label: string, chargedPaise: number | null, shownRupees: number): PriceCheck => ({ label, charged: rupees(chargedPaise), shown: rupees(shownRupees * 100), same: chargedPaise === null ? null : chargedPaise === shownRupees * 100 });
  const priceChecks: PriceCheck[] = [
    check("Extra number, a month", ps ? n(ps.extra_number_paise) : null, PLAN_FACTS.extraNumber),
    // what a new business really gets now: with the phone step off that is the e-mail-only amount, not the phone-step one (it showed a false "different", 21 Dec 2026)
    check("Free start credit", signup && signup.phone_required === false ? n(signup.email_only_paise) : ps ? n(ps.free_start_paise) : null, PLAN_FACTS.freeStart),
    { label: "GST", charged: ps && n(ps.gst_bps) !== null ? `${(n(ps.gst_bps) as number) / 100}%` : "not known", shown: `${PLAN_FACTS.gstPercent}%`, same: ps && n(ps.gst_bps) !== null ? n(ps.gst_bps) === PLAN_FACTS.gstPercent * 100 : null },
  ];
  const plans = (Array.isArray(prices.plans) ? prices.plans.slice(0, 20) : []).filter(isRec).map((p) => {
    const id = s(p.id, 40) ?? "?";
    const monthly = n(p.monthly_paise);
    const shown = PUBLIC_PLANS.find((x) => x.id === id);
    if (shown) priceChecks.push(check(`Plan ${shown.name}, a month`, monthly, shown.monthly));
    return { id, name: s(p.name, 60) ?? id, monthly: rupees(monthly), minutes: n(p.included_minutes) === null ? "none" : String(n(p.included_minutes)), onSale: onSaleOf(id, o) };
  });
  const apiFlags = isRec(o.api_flags) ? Object.entries(o.api_flags).filter(([k]) => /^[a-z0-9_]{1,40}$/.test(k)).map(([name, v]) => ({ name, value: v === true ? "on" : v === false ? "off" : (s(v, 40) ?? "?") })).sort((x, y) => x.name.localeCompare(y.name)) : [];
  const door = isRec(o.door) ? s(o.door.statements_version, 30) : null;
  let controls: PlatformSwitches;
  try {
    controls = parsePlatformSwitches(json);
  } catch {
    controls = { picker: null, outboxOn: null, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] }; // an odd picker part is "not known": no buttons, never a failed page
  }
  return { switches, versions: versionRows, doorVersion: door, prices: priceChecks, plans, apiFlags, controls };
}

export function samplePlatformSettingsJson() {
  return {
    flags: { outbox_enabled: true, terms_required_for_workspace: true, billing_enforced: false, lapse_erasure: false },
    picker: { enabled: true, daily_cap: 10, max_per_workspace: 1, today: 3 },
    outbound: { paused: false, daily_cap_default: 20 },
    number_rent_on: true,
    signup: { open: true, phone_required: false, trial_daily_cap: 50, email_only_paise: 3000, email_only_daily_cap: 20, terms_version: LEGAL_VERSION, privacy_version: LEGAL_VERSION, aup_version: "2026-11-30" },
    door: { statements_version: "2026-12-14", recorded_at: "2026-12-14T10:00:00Z" },
    prices: { plans: [{ id: "payg", name: "Pay per use", monthly_paise: 0, yearly_paise: 0, included_minutes: null, rate_paise_per_minute: 500, numbers_included: 0 }], settings: { gst_bps: 1800, free_start_paise: 3000, extra_number_paise: 49900, inbound_floor_paise: 0, topup_min_paise: 10000, topup_max_paise: 1000000 } },
    versions: { terms: { api: LEGAL_VERSION, database: LEGAL_VERSION, mismatch: false }, privacy: { api: LEGAL_VERSION, database: LEGAL_VERSION, mismatch: false } },
    api_flags: { phone_picker: true, telephony_mode: "live", outbound_real: false },
  };
}

export const canSeePlatformPage = (role: StaffRole) => role === "owner" || role === "support" || role === "finance";

export async function readPlatform(role: StaffRole): Promise<Result<PlatformView>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parsePlatform(await apiRequest("/v1/admin/platform/settings", t)), "platform");
  }
  return attempt(async () => {
    if (!canSeePlatformPage(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parsePlatform(samplePlatformSettingsJson());
  }, "platform");
}

/** The plan new businesses start on (C1's P2-C #1623, `GET /v1/admin/platform/signup-plan`; owner, support, finance): the plan id now and the plans offered. Odd ids are left out; null = not read. */
export type SignupPlan = { plan: string; offered: string[] };
const PLAN = /^[a-z][a-z0-9_]{1,40}$/;
export function parseSignupPlan(raw: unknown): SignupPlan {
  const o = rec(raw, "signup plan");
  const plan = typeof o.plan === "string" && PLAN.test(o.plan) ? o.plan : bad("signup_plan.plan");
  const offered = (Array.isArray(o.offered) ? o.offered : []).filter((x): x is string => typeof x === "string" && PLAN.test(x)).slice(0, 20);
  return { plan, offered: offered.includes(plan) ? offered : [plan, ...offered] };
}
export async function readSignupPlan(role: StaffRole): Promise<Result<SignupPlan>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseSignupPlan(await apiRequest("/v1/admin/platform/signup-plan", t)), "signup-plan");
  }
  return attempt(async () => {
    if (!canSeePlatform(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseSignupPlan({ plan: "early_access", offered: ["early_access", "payg"] });
  }, "signup-plan");
}

