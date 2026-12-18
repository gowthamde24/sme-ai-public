import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, rec } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * The platform's two switches that were SQL only (staff console P0, 18 Dec 2026; C1's PR-1 #1572 and PR-2 #1573):
 * - read: `GET /v1/admin/platform/settings` (owner, support, finance; no log row) -> `picker {enabled, daily_cap, max_per_workspace, today}` and `flags.outbox_enabled`;
 * - change (owner only, a reason, a typed word, one staff-log row): `POST /v1/admin/settings/picker {enabled, daily_cap, reason_code, reason_text, confirm: "PICKER"}` and
 *   `POST /v1/admin/settings/whatsapp-outbox {enabled, reason_code, reason_text, confirm: "WHATSAPP-OFF" | "WHATSAPP-ON"}` (lib/staff/controls.ts sends them).
 * Only the parts these two cards use are read here; the Platform page (prices, versions) reads the rest later. A server without the route answers 404: the card says "Not available yet". SERVER ONLY.
 */
export type PlatformSwitches = {
  picker: { enabled: boolean; dailyCap: number; maxPerWorkspace: number | null; today: number | null } | null;
  /** all WhatsApp sending (`flags.outbox_enabled`); null = the API did not say */
  outboxOn: boolean | null;
};

export const PICKER_CAP_MIN = 1;
export const PICKER_CAP_MAX = 50;
export const canSeePlatform = (role: StaffRole) => role === "owner" || role === "support" || role === "finance";
/** Both switches are the staff Owner's only (the database's admin_picker_set and admin_outbox_set). */
export const canChangeSwitches = (role: StaffRole) => role === "owner";

const optCount = (v: unknown, what: string): number | null => (v === null || v === undefined ? null : int(v, what));

export function parsePlatformSwitches(json: unknown): PlatformSwitches {
  const o = rec(json, "platform settings");
  const p = o.picker === null || o.picker === undefined ? null : rec(o.picker, "picker");
  const flags = o.flags === null || o.flags === undefined ? {} : rec(o.flags, "flags");
  return {
    picker: p ? { enabled: bool(p.enabled, "picker.enabled"), dailyCap: int(p.daily_cap, "picker.daily_cap"), maxPerWorkspace: optCount(p.max_per_workspace, "picker.max_per_workspace"), today: optCount(p.today, "picker.today") } : null,
    outboxOn: typeof flags.outbox_enabled === "boolean" ? flags.outbox_enabled : null,
  };
}

export function samplePlatformJson() {
  return { flags: { outbox_enabled: true }, picker: { enabled: true, daily_cap: 10, max_per_workspace: 1, today: 3 } };
}

const on = () => staffConsole() === "on";

export async function readPlatformSwitches(role: StaffRole): Promise<Result<PlatformSwitches>> {
  if (on()) {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parsePlatformSwitches(await apiRequest("/v1/admin/platform/settings", t)), "platform");
  }
  return attempt(async () => {
    if (!canSeePlatform(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parsePlatformSwitches(samplePlatformJson());
  }, "platform");
}
