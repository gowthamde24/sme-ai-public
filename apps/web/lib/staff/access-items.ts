import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { isRec, optIso, optStr, rec, uuid, word } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * A business's API keys and calendar links (C1's P1 PR-7, `GET /v1/admin/businesses/{t}/access-items?access_id=`; owner and support, behind the 15-minute profile grant; one read row the shop does not see): what staff may
 * stop. Never a key itself or its hash: a name, the mode, the first and last characters. A bad row is left out. SERVER ONLY.
 */
export type DevKey = { id: string; name: string; mode: string | null; prefix: string | null; last4: string | null; createdAt: string | null; lastUsedAt: string | null; revokedAt: string | null };
export type CalendarLink = { userId: string; email: string; active: boolean; createdAt: string | null; lastUsedAt: string | null };
export type AccessItems = { keys: DevKey[]; links: CalendarLink[] };

const rows = <T,>(v: unknown, max: number, one: (x: Record<string, unknown>) => T): T[] =>
  (Array.isArray(v) ? v.slice(0, max) : []).flatMap((r) => {
    if (!isRec(r)) return [];
    try {
      return [one(r)];
    } catch {
      return [];
    }
  });

export function parseAccessItems(raw: unknown): AccessItems {
  const o = rec(raw, "access items");
  return {
    keys: rows(o.developer_keys, 100, (x) => ({
      id: uuid(x.id, "key.id"),
      name: optStr(x.name, "key.name", 120) ?? "",
      mode: x.mode === null || x.mode === undefined ? null : word(x.mode, "key.mode", 20),
      prefix: optStr(x.prefix, "key.prefix", 24),
      last4: optStr(x.last4, "key.last4", 8),
      createdAt: optIso(x.created_at, "key.created_at"),
      lastUsedAt: optIso(x.last_used_at, "key.last_used_at"),
      revokedAt: optIso(x.revoked_at, "key.revoked_at"),
    })),
    links: rows(o.calendar_links, 200, (x) => ({
      userId: uuid(x.user_id, "link.user_id"),
      email: optStr(x.email, "link.email", 200) ?? "",
      active: x.active === true,
      createdAt: optIso(x.created_at, "link.created_at"),
      lastUsedAt: optIso(x.last_used_at, "link.last_used_at"),
    })),
  };
}

export function sampleAccessItemsJson() {
  return {
    developer_keys: [
      { id: "9a000000-0000-4000-8000-000000000001", name: "Website form", mode: "live", prefix: "sk_live_", last4: "3f9a", created_at: "2026-12-10T08:00:00Z", last_used_at: "2026-12-19T06:00:00Z", revoked_at: null },
      { id: "9a000000-0000-4000-8000-000000000002", name: "Old test", mode: "test", prefix: "sk_test_", last4: "11b0", created_at: "2026-12-01T08:00:00Z", last_used_at: null, revoked_at: "2026-12-05T08:00:00Z" },
    ],
    calendar_links: [
      { user_id: "5a5a5a5a-0000-4000-8000-000000000002", email: "sh•••@gmail.com", active: true, created_at: "2026-12-12T08:00:00Z", last_used_at: "2026-12-19T05:00:00Z" },
      { user_id: "6b6b6b6b-0000-4000-8000-000000000002", email: "co•••@gmail.com", active: false, created_at: null, last_used_at: null },
    ],
  };
}

export const canSeeAccessItems = (role: StaffRole) => role === "owner" || role === "support";

export async function readAccessItems(role: StaffRole, tenantId: string, access: string): Promise<Result<AccessItems>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseAccessItems(await apiRequest(`/v1/admin/businesses/${encodeURIComponent(tenantId)}/access-items?access_id=${encodeURIComponent(access)}`, t)), "access-items");
  }
  return attempt(async () => {
    if (!canSeeAccessItems(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    if (!access.startsWith("mock-access-")) throw new ApiRequestError(403, "access_required", "Open the business first.");
    return parseAccessItems(sampleAccessItemsJson());
  }, "access-items");
}
