import { ApiContractError, ApiRequestError, apiRequest } from "@/lib/api/client";
import { bad, bool, counts, int, optInt, optIso, optStr, rec } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type OutOutcome, PAUSE_WORD, type PauseKind } from "./outbound-words";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * "Outgoing calls" in the staff console (C1's docs/contracts/admin-outbound.md, 16 Dec 2026): `GET /v1/admin/telephony/outbound` (owner, support, finance) is the API's switches, the instant staff pause, the default daily cap
 * and today's figures; `POST .../pause {paused, reason}` and `PUT .../limits {daily_cap_default, reason}` are the OWNER's (one staff-log row each). The API has no typed word: PAUSE / RESUME is this console's own check
 * before it sends. A 404 means the routes are not deployed yet. SERVER ONLY.
 */
export const MODES = ["off", "sandbox", "live"] as const;
export type Mode = (typeof MODES)[number];
export const CAP_MAX = 10_000;

export type OutboundState = {
  mode: Mode | null;
  liveConfirmed: boolean | null;
  outboundReal: boolean | null;
  outboundEnabled: boolean | null;
  paused: boolean;
  pausedReason: string | null;
  pausedAt: string | null;
  dailyCapDefault: number | null;
  callsToday: { placed: number; refused: number; answered: number };
  refusalsByReason: Record<string, number>;
  abandonedRate24h: number | null;
  complaintsPausedWorkspaces: number;
  workspacesWithOutboundOn: number;
};

const optBool = (v: unknown, what: string): boolean | null => (v === null || v === undefined ? null : bool(v, what));
const optPercent = (v: unknown, what: string): number | null => (v === null || v === undefined ? null : typeof v === "number" && Number.isFinite(v) && v >= 0 && v <= 100 ? v : bad(what));
function optMode(v: unknown): Mode | null {
  if (v === null || v === undefined) return null;
  return typeof v === "string" && (MODES as readonly string[]).includes(v) ? (v as Mode) : bad("mode");
}

/** Strict: a wrong shape is an ApiContractError. `paused` is fail-closed: anything but an explicit false reads as paused. */
export function parseOutbound(raw: unknown): OutboundState {
  const o = rec(raw, "outbound");
  const t = rec(o.calls_today, "calls_today");
  return {
    mode: optMode(o.mode),
    liveConfirmed: optBool(o.live_confirmed, "live_confirmed"),
    outboundReal: optBool(o.outbound_real, "outbound_real"),
    outboundEnabled: optBool(o.outbound_enabled, "outbound_enabled"),
    paused: o.paused !== false,
    pausedReason: optStr(o.paused_reason, "paused_reason", 300),
    pausedAt: optIso(o.paused_at, "paused_at"),
    dailyCapDefault: optInt(o.daily_cap_default, "daily_cap_default", 1, CAP_MAX),
    callsToday: { placed: int(t.placed, "placed"), refused: int(t.refused, "refused"), answered: int(t.answered, "answered") },
    refusalsByReason: counts(o.refusals_by_reason, "refusals_by_reason"),
    abandonedRate24h: optPercent(o.abandoned_rate_24h, "abandoned_rate_24h"),
    complaintsPausedWorkspaces: int(o.complaints_paused_workspaces, "complaints_paused_workspaces"),
    workspacesWithOutboundOn: int(o.workspaces_with_outbound_on, "workspaces_with_outbound_on"),
  };
}

/** The contract's rule: ON only when the mode is live, live is confirmed, the real-outbound switch is on and staff have not paused. */
export const realOutboundOn = (s: OutboundState): boolean => s.mode === "live" && s.liveConfirmed === true && s.outboundReal === true && !s.paused;

/** One sentence per switch that keeps real outbound off (empty when it is on). */
export function whyOff(s: OutboundState): string[] {
  const out: string[] = [];
  if (s.mode === null) out.push("The API could not say its telephony mode.");
  else if (s.mode === "off") out.push("Telephony is off on this API (TELEPHONY_MODE is off).");
  else if (s.mode === "sandbox") out.push("Telephony is in sandbox mode: only test numbers are called (TELEPHONY_MODE is sandbox).");
  if (s.liveConfirmed !== true) out.push(s.liveConfirmed === null ? "The API could not say whether live mode is confirmed." : "Live mode is not confirmed (TELEPHONY_LIVE_CONFIRMED is off).");
  if (s.outboundReal !== true) out.push(s.outboundReal === null ? "The API could not say whether the real-outbound switch is on." : "The real-outbound switch is off (OUTBOUND_REAL: changed by a settings release, not on this page).");
  if (s.paused) out.push("Staff have paused all outgoing calls (the button below).");
  return out;
}

/** The refusals of today, most first. */
export const refusalRows = (s: OutboundState): [string, number][] => Object.entries(s.refusalsByReason).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));

export function sampleOutboundJson() {
  return {
    mode: "sandbox",
    live_confirmed: false,
    outbound_real: false,
    outbound_enabled: true,
    paused: false,
    paused_reason: null,
    paused_at: null,
    daily_cap_default: 20,
    calls_today: { placed: 12, refused: 5, answered: 9 },
    refusals_by_reason: { no_proof_of_request: 2, outside_hours: 2, daily_cap: 1 },
    abandoned_rate_24h: 1.5,
    complaints_paused_workspaces: 0,
    workspaces_with_outbound_on: 3,
  };
}

export const canSeeOutbound = (role: StaffRole) => role === "owner" || role === "support" || role === "finance";

export async function readOutbound(role: StaffRole): Promise<Result<OutboundState>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseOutbound(await apiRequest("/v1/admin/telephony/outbound", t)), "outbound");
  }
  return attempt(async () => {
    if (!canSeeOutbound(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseOutbound(sampleOutboundJson());
  }, "outbound");
}

const reasonOk = (r: string) => r.length >= 3 && r.length <= 300;

function refusal(error: unknown): OutOutcome {
  if (error instanceof ApiRequestError) {
    if (error.status === 401) return "signed_out";
    if (error.status === 403) return "not_owner";
    if (error.status === 404) return "off";
    if (error.code === "reason_required") return "reason";
    if (error.status === 422) return "invalid";
  }
  if (error instanceof ApiContractError) return "unclear"; // the API said yes in a shape we do not know: it may have changed
  return "failed";
}

/** Pause or resume ALL real outbound calls (the owner): the typed word and the reason are checked here; the API checks the role, the reason AND the typed word again (C1's PR-2, 18 Dec 2026: `confirm` PAUSE or RESUME is required; an older API refuses the extra key, so this ships with that API). */
export async function pressPause(role: StaffRole, kind: PauseKind, confirm: string, reason: string): Promise<OutOutcome> {
  if (role !== "owner") return "not_owner";
  if (confirm.trim() !== PAUSE_WORD[kind]) return "confirm_mismatch";
  const why = reason.trim();
  if (!reasonOk(why)) return "reason";
  const want = kind === "pause";
  if (staffConsole() !== "on") return want ? "paused" : "resumed"; // the made-up console: nothing is sent
  const t = (await requireUser()).accessToken;
  try {
    const got = rec(await apiRequest("/v1/admin/telephony/outbound/pause", t, { method: "POST", body: JSON.stringify({ paused: want, reason: why, confirm: PAUSE_WORD[kind] }) }), "pause answer");
    const now = bool(got.paused, "paused");
    if (now !== want) return "unclear";
    return now ? "paused" : "resumed";
  } catch (error) {
    return refusal(error);
  }
}

/** The form's daily limit: a whole number from 1 to 10,000, or "no platform limit" (null); undefined when it is not one of those. */
export function capFrom(text: string, none: boolean): number | null | undefined {
  if (none) return null;
  const t = text.trim();
  if (!/^\d{1,5}$/.test(t)) return undefined;
  const n = Number(t);
  return n >= 1 && n <= CAP_MAX ? n : undefined;
}

/** Set the default daily cap of real outbound calls per workspace (the owner), with a reason. */
export async function setDailyCap(role: StaffRole, text: string, none: boolean, reason: string): Promise<OutOutcome> {
  if (role !== "owner") return "not_owner";
  const cap = capFrom(text, none);
  if (cap === undefined) return "invalid";
  const why = reason.trim();
  if (!reasonOk(why)) return "reason";
  if (staffConsole() !== "on") return cap === null ? "cap_removed" : "cap_set";
  const t = (await requireUser()).accessToken;
  try {
    const got = rec(await apiRequest("/v1/admin/telephony/outbound/limits", t, { method: "PUT", body: JSON.stringify({ daily_cap_default: cap, reason: why }) }), "limits answer");
    const now = optInt(got.daily_cap_default, "daily_cap_default", 1, CAP_MAX);
    if (now !== cap) return "unclear";
    return now === null ? "cap_removed" : "cap_set";
  } catch (error) {
    return refusal(error);
  }
}
