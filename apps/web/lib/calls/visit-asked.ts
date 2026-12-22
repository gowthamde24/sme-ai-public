/**
 * "Book this visit" (C1, 22 Dec 2026; services/ai-api/app/telephony/models.py VisitAskedOut): a call that asked for a visit carries `visit_asked` on the call list and the call detail.
 * `at` is set ONLY when the caller agreed a clear date and time (the screen preselects it and the person still confirms); null = the person picks a day and a free time from GET /visits/slots, never a guess.
 * `bookable` says whether the one press can work; `reason` why not. An older API sends no `visit_asked`: the field is then undefined and nothing new is drawn.
 * Pure: shared by the parser (lib/api/calls.ts), the Today read and the screens.
 */
export const VISIT_ASKED_REASONS = ["test_call", "no_number", "already_booked", "do_not_call", "visit_cancelled"] as const;
export type VisitAskedReason = (typeof VISIT_ASKED_REASONS)[number];
export type VisitAsked = { at: string | null; dayText: string | null; timeText: string | null; bookable: boolean; reason: VisitAskedReason | null };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown): string | null => (typeof v === "string" && v.trim() !== "" ? v.trim().replace(/\s+/g, " ").slice(0, 120) : null);

/**
 * `undefined` = the API did not send the field (older API: draw nothing new); `null` = the call did not ask for a visit. A reason the web does not know yet is read as "not bookable, no sentence" (never a button the API would refuse).
 * A body that is not an object is treated as absent.
 */
export function parseVisitAsked(v: unknown): VisitAsked | null | undefined {
  if (v === undefined) return undefined;
  if (v === null) return null;
  if (!isRecord(v)) return undefined;
  const at = typeof v.at === "string" && v.at.length <= 40 && /^\d{4}-\d{2}-\d{2}T/.test(v.at) && !Number.isNaN(Date.parse(v.at)) ? v.at : null;
  const known = (VISIT_ASKED_REASONS as readonly unknown[]).includes(v.reason) ? (v.reason as VisitAskedReason) : null;
  const unknownReason = v.reason !== null && v.reason !== undefined && known === null;
  return { at, dayText: text(v.day_text), timeText: text(v.time_text), bookable: v.bookable === true && known === null && !unknownReason, reason: known };
}

/** The name to prefill "Book this visit" with: the API's `name` (only a REAL name: the contact's, or one the caller gave), else the name captured on the call; null when there is none. */
export function callerName(json: Record<string, unknown>): string | null {
  const given = isRecord(json.captured) ? json.captured.name : null;
  return text(json.name) ?? text(given);
}

/** The roles that may book from a call (C1: Owner, Admin, Sales). Everyone else sees no button. */
export const mayBookFromCall = (role: string | null | undefined): boolean => role === "owner" || role === "admin" || role === "sales";

/** The caller's own words for the day and the time ("Saturday", "evening"), joined; null when there are none. Shown as the caller said them, never turned into a date. */
export const saidWords = (a: VisitAsked): string | null => [a.dayText, a.timeText].filter(Boolean).join(", ") || null;
