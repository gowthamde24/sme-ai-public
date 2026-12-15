import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, list, rec, str, uuid } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * "AI watch" in the staff console (C1, 14 Dec 2026, with the payer pause): which businesses spend AI today against their day cap, who is paused, and a per-business day limit staff can raise or reset.
 * `GET /v1/admin/ai-watch` -> {items:[{tenant_id, name, payer, day_spend_paise, day_pause_paise, day_percent, paused, has_override}]}; `PUT /v1/admin/businesses/{t}/ai-limit {day_rupees (0-500 | null = the plan's own),
 * reason_code, reason_text}` (one audit row). A paying business that hits its cap reads "a short rest today... we will raise your limit": this page is where staff raise it. Owner and support. SERVER ONLY.
 */
export type AiWatchRow = { tenantId: string; name: string; payer: boolean; daySpendPaise: number; dayPausePaise: number; dayPercent: number; paused: boolean; hasOverride: boolean };

export function parseAiWatch(raw: unknown): AiWatchRow[] {
  return list(rec(raw, "ai watch").items, "ai watch", 5000).map((r) => {
    const x = rec(r, "ai watch row");
    return {
      tenantId: uuid(x.tenant_id, "tenant_id"),
      name: str(x.name, "name", 200),
      payer: bool(x.payer, "payer"),
      daySpendPaise: int(x.day_spend_paise, "day_spend_paise"),
      dayPausePaise: int(x.day_pause_paise, "day_pause_paise"),
      dayPercent: int(x.day_percent, "day_percent"),
      paused: bool(x.paused, "paused"),
      hasOverride: bool(x.has_override, "has_override"),
    };
  });
}

/** Paused first, then the nearest to the cap; paying businesses before free ones at the same point. */
export const sortAiWatch = (rows: readonly AiWatchRow[]): AiWatchRow[] =>
  [...rows].sort((a, b) => Number(b.paused) - Number(a.paused) || b.dayPercent - a.dayPercent || Number(b.payer) - Number(a.payer) || a.name.localeCompare(b.name));

export const AI_WATCH_FILTERS = ["all", "paused", "near", "payer"] as const;
export type AiWatchFilter = (typeof AI_WATCH_FILTERS)[number];
export function filterAiWatch(rows: readonly AiWatchRow[], f: AiWatchFilter): AiWatchRow[] {
  return rows.filter((r) => f === "all" || (f === "paused" && r.paused) || (f === "near" && !r.paused && r.dayPercent >= 80) || (f === "payer" && r.payer));
}

export function sampleAiWatchJson() {
  return {
    items: [
      { tenant_id: "00000000-0000-4000-8000-000000000002", name: "Sample Salon", payer: true, day_spend_paise: 15000, day_pause_paise: 15000, day_percent: 100, paused: true, has_override: false },
      { tenant_id: "00000000-0000-4000-8000-000000000003", name: "Sample Coaching", payer: false, day_spend_paise: 4200, day_pause_paise: 5000, day_percent: 84, paused: false, has_override: false },
      { tenant_id: "00000000-0000-4000-8000-000000000004", name: "Sample Silks", payer: true, day_spend_paise: 9000, day_pause_paise: 30000, day_percent: 30, paused: false, has_override: true },
    ],
  };
}

export const canSeeAiWatch = (role: StaffRole) => role === "owner" || role === "support";

export async function readAiWatch(role: StaffRole): Promise<Result<AiWatchRow[]>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseAiWatch(await apiRequest("/v1/admin/ai-watch", t)), "ai-watch");
  }
  return attempt(async () => {
    if (!canSeeAiWatch(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseAiWatch(sampleAiWatchJson());
  }, "ai-watch");
}

export const AI_LIMIT_OUTCOMES = ["raised", "reset", "invalid", "not_allowed", "not_found", "failed", "signed_out"] as const;
export type AiLimitOutcome = (typeof AI_LIMIT_OUTCOMES)[number];
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

/** The form: a day limit in whole rupees (0 to 500), or empty = back to the plan's own; a reason of 3 to 300 characters. Checked here as the API checks it again. */
/** The business comes bound to the action from the row (never a form field: test/workspace-scope.test.ts); the form carries only the rupees and the reason. */
export function readLimitForm(tenantId: string, form: FormData): { tenantId: string; dayRupees: number | null; reason: string } | null {
  const raw = String(form.get("rupees") ?? "").trim();
  const reason = String(form.get("reason") ?? "").trim();
  if (!UUID.test(tenantId)) return null;
  const dayRupees = raw === "" ? null : Number(raw);
  if (dayRupees !== null && (!Number.isInteger(dayRupees) || dayRupees < 0 || dayRupees > 500)) return null;
  if (reason.length < 3 || reason.length > 300) return null;
  return { tenantId, dayRupees, reason };
}

export async function setAiLimit(role: StaffRole, tenantId: string, dayRupees: number | null, reason: string): Promise<AiLimitOutcome> {
  if (!canSeeAiWatch(role)) return "not_allowed";
  const ok: AiLimitOutcome = dayRupees === null ? "reset" : "raised";
  if (staffConsole() !== "on") return ok; // the made-up console: nothing is sent
  const t = (await requireUser()).accessToken;
  try {
    await apiRequest(`/v1/admin/businesses/${tenantId}/ai-limit`, t, { method: "PUT", body: JSON.stringify({ day_rupees: dayRupees, reason_code: "other", reason_text: reason.slice(0, 300) }) });
    return ok;
  } catch (error) {
    if (error instanceof ApiRequestError) {
      if (error.status === 401) return "signed_out";
      if (error.status === 403) return "not_allowed";
      if (error.status === 404) return "not_found";
      if (error.status === 422) return "invalid";
    }
    return "failed";
  }
}
