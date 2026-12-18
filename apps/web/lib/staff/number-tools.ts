import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { isCanonicalUuid } from "@/lib/api/crm";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * The number tools of one business (staff console P0, 18 Dec 2026; C1's #1574 and PR-5): read from the business settings (`GET /v1/admin/businesses/{t}/settings?access_id=`, owner and support, under the grant):
 * its numbers and the ones being set up, each with its row `id` (PR-5), and its verification. The tools act by that id (never the full number, which the read does not give):
 * - a number being set up: "Send to our team" (`needs_team`), or with the team: "Try again" (`retry`): owner and support;
 * - a number waiting for proof: "Mark working" (`ready`, the word READY): the staff Owner, and only with a real answered call of 10 s or more in the last 14 days (409 no_call_evidence);
 * - stop or keep renewing one number (STOP / RENEW): owner (finance has no support view of a business);
 * - a stuck or submitted verification back to "in progress", or a stuck one back to the start: owner and support.
 * Every change has a reason and is in the shop's activity. A row without an id (an API before PR-5) gets no button, never a guess. SERVER ONLY.
 */
/** `renews` (C1's PR-5): true = renews each month, false = staff stopped renewing it; absent (an older API) = not known, so both renewal buttons are offered. */
export type ToolNumber = { id: string | null; last4: string; state: string; boughtAt: string | null; paidUntil: string | null; rentStatus: string | null; renews?: boolean };
export type ToolSetup = { id: string | null; last4: string; state: string; reason: string | null; attempts: number | null };
export type ToolVerification = { state: string; reason: string | null } | null;
export type NumberTools = { numbers: ToolNumber[]; settingUp: ToolSetup[]; verification: ToolVerification };

type Rec = Record<string, unknown>;
const isRec = (v: unknown): v is Rec => typeof v === "object" && v !== null && !Array.isArray(v);
const w = (v: unknown): string | null => (typeof v === "string" && /^[a-z0-9_.-]{1,60}$/i.test(v) ? v : null);
const last4 = (v: unknown): string => (typeof v === "string" && /^\d{4}$/.test(v) ? v : "????");
const iso = (v: unknown): string | null => (typeof v === "string" && v.length <= 40 && !Number.isNaN(Date.parse(v)) ? v : null);
const rowId = (v: unknown): string | null => (typeof v === "string" && isCanonicalUuid(v) ? v : null);
const rows = (v: unknown): Rec[] => (Array.isArray(v) ? v.slice(0, 50).filter(isRec) : []);

export function parseNumberTools(json: unknown): NumberTools {
  const o: Rec = isRec(json) ? json : {};
  const n: Rec = isRec(o.numbers) ? o.numbers : {};
  const v = isRec(o.verification) ? o.verification : null;
  return {
    numbers: rows(n.items).map((x) => ({ id: rowId(x.id), last4: last4(x.last4), state: w(x.state) ?? "unknown", boughtAt: iso(x.bought_at), paidUntil: iso(x.paid_until), rentStatus: w(x.rent_status), ...(typeof x.renews === "boolean" ? { renews: x.renews } : {}) })),
    settingUp: rows(n.setting_up).map((x) => ({ id: rowId(x.id), last4: last4(x.last4), state: w(x.state) ?? "unknown", reason: w(x.reason), attempts: typeof x.attempts === "number" ? x.attempts : null })),
    verification: v ? { state: w(v.state) ?? "unknown", reason: w(v.reason) } : null,
  };
}

/** Which tools a row offers (by its state; the API decides again). */
export const setupMove = (s: ToolSetup): "needs_team" | "retry" | null => (["started", "bought", "mapped", "routed"].includes(s.state) ? "needs_team" : s.state === "needs_team" ? "retry" : null);
export const canMarkWorking = (x: ToolNumber): boolean => x.state === "getting_ready";
export const kycMoves = (v: ToolVerification): ("in_progress" | "created")[] => (!v ? [] : v.state === "stuck" ? ["in_progress", "created"] : v.state === "submitted" ? ["in_progress"] : []);
export const canSeeNumberTools = (role: StaffRole) => role === "owner" || role === "support";

export function sampleNumberToolsJson() {
  return {
    numbers: {
      items: [
        { id: "7a7a7a7a-0000-4000-8000-000000000001", last4: "2464", state: "calls_on", bought_at: "2026-12-09T08:00:00Z", paid_until: "2027-01-09T08:00:00Z", rent_status: "active", renews: true },
        { id: "7a7a7a7a-0000-4000-8000-000000000002", last4: "0517", state: "getting_ready", bought_at: "2026-12-17T08:00:00Z", paid_until: null, rent_status: null },
      ],
      setting_up: [{ id: "8b8b8b8b-0000-4000-8000-000000000001", last4: "7781", state: "mapped", reason: null, attempts: 2, started_at: "2026-12-18T06:00:00Z" }],
    },
    verification: { state: "stuck", reason: "pan_mismatch" },
  };
}

export async function readNumberTools(role: StaffRole, tenantId: string, access: string): Promise<Result<NumberTools>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseNumberTools(await apiRequest(`/v1/admin/businesses/${encodeURIComponent(tenantId)}/settings?access_id=${encodeURIComponent(access)}`, t)), "number tools");
  }
  return attempt(async () => {
    if (!canSeeNumberTools(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    if (!access.startsWith("mock-access-")) throw new ApiRequestError(403, "access_required", "Open the business first.");
    return parseNumberTools(sampleNumberToolsJson());
  }, "number tools");
}
