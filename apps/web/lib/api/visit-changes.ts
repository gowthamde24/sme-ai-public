import { ApiAuthError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad } from "./shape";

/**
 * A caller asked on the phone to MOVE or CANCEL a visit (C1, 27 Dec 2026; docs/contracts/call-visit-changes.md; the API's switch CALL_VISIT_CHANGES is off by default). The Today item `visit_change_requested` carries the ready
 * sentence; this reads which wish it is (`GET /visit-changes`, Owner, Admin, Sales) and whether it was clear on the call, and decides it (`POST /visit-changes/{id}/decision`). While the route is missing or the switch is off the
 * read gives NOTHING and no error: the Today row then only opens the call.
 */
export type VisitChange = { id: string; wish: "move" | "cancel"; clear: boolean; open: boolean; /** the visit's present time (ISO) and the new one the caller agreed (null: no time was agreed, or it is a cancel) */ fromAt: string | null; toAt: string | null };
const iso = (v: unknown): string | null => (typeof v === "string" && !Number.isNaN(Date.parse(v)) ? v : null);

const rec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

export function parseVisitChanges(json: unknown): VisitChange[] {
  if (!rec(json) || !Array.isArray(json.items)) return [];
  return json.items.flatMap((r): VisitChange[] => {
    if (!rec(r) || typeof r.id !== "string" || !isCanonicalUuid(r.id) || (r.wish !== "move" && r.wish !== "cancel")) return [];
    return [{ id: r.id, wish: r.wish, clear: r.clear === true, open: r.status === "open", fromAt: iso(r.from_at), toAt: iso(r.to_at) }];
  });
}

/** The visit-change requests of this workspace by id; an empty map for ANY failure (a route that is not there yet, a switch that is off, a role that may not read it). A rejected session still goes to sign-in. */
export async function readVisitChanges(token: string, tenantId: string): Promise<Map<string, VisitChange>> {
  if (!isCanonicalUuid(tenantId)) return new Map();
  try {
    return new Map(parseVisitChanges(await apiRequest(`/v1/tenants/${tenantId}/visit-changes`, token)).map((c) => [c.id, c]));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return new Map();
  }
}

export const VISIT_DECISIONS = ["accept", "decline"] as const;
export type VisitDecision = (typeof VISIT_DECISIONS)[number];

/** "Move the visit" / "Cancel the visit" (accept) or "Leave it" (decline). Pressing twice changes nothing twice (the API's rule). A 409 (the time was taken, the shop is closed then, the request is over) is the caller's to word. */
export async function decideVisitChange(token: string, tenantId: string, id: string, decision: VisitDecision): Promise<void> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(id)) bad("visit change id");
  await apiRequest(`/v1/tenants/${tenantId}/visit-changes/${id}/decision`, token, { method: "POST", body: JSON.stringify({ decision }) });
}
