import { ApiAuthError, apiRequest } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";

/**
 * What each AI team MEMBER did today (C1's docs/contracts/ai-team.md 1b, `GET /ai-team/members`, live since release 9l; Owner, Admin, Sales): the calls, how many were answered, how many are interested and the minutes of the
 * India day, and the member's last three finished calls (closed words only: no number, name, transcript or summary). Read BY the employee's id and drawn on its card; a member the API does not list shows what it showed before.
 * STRICTLY OPTIONAL: any failure is null (no numbers drawn); only an expired sign-in is passed on. SERVER ONLY.
 */
export const CALL_STATES = ["completed", "no_answer", "busy", "voicemail", "failed"] as const;
export type MemberCallState = (typeof CALL_STATES)[number];
export type MemberCall = { at: string; inbound: boolean; state: MemberCallState; category: string | null; seconds: number | null; callId: string | null };
export type MemberDay = { calls: number; answered: number; interested: number; minutes: number; last: MemberCall[] };

const LOCALE: Record<string, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN" };
/** The time of a call in India time, in the person's language: "10:30 am". */
export const clockIn = (iso: string, lang: string): string => new Intl.DateTimeFormat(LOCALE[lang] ?? "en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(iso));

const dayIn = (ms: number): string => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
/** A call's time: "6:14 pm" today (India time), "19 Dec, 6:14 pm" on any other day, so an older call under "Today" is never read as today's (app audit 22 Dec, item 19). */
export const whenIn = (iso: string, lang: string, now: number = Date.now()): string => {
  const at = Date.parse(iso);
  if (Number.isNaN(at)) return "";
  if (dayIn(at) === dayIn(now)) return clockIn(iso, lang);
  return new Intl.DateTimeFormat(LOCALE[lang] ?? "en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(at));
};

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const count = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? Math.min(Math.trunc(v), 10_000_000) : 0);

export function parseMembers(json: unknown): Record<string, MemberDay> | null {
  if (!isRec(json) || !Array.isArray(json.members)) return null;
  const out: Record<string, MemberDay> = {};
  for (const m of json.members) {
    if (!isRec(m) || typeof m.id !== "string" || !isCanonicalUuid(m.id) || !isRec(m.did_today)) continue;
    const last = (Array.isArray(m.last_outcomes) ? m.last_outcomes : []).flatMap((c): MemberCall[] => {
      if (!isRec(c) || typeof c.at !== "string" || Number.isNaN(Date.parse(c.at))) return [];
      const state = (CALL_STATES as readonly unknown[]).includes(c.state) ? (c.state as MemberCallState) : null;
      if (!state) return [];
      return [{ at: c.at, inbound: c.direction !== "outbound", state, category: typeof c.category === "string" && /^[a-z_]{1,30}$/.test(c.category) ? c.category : null, seconds: typeof c.seconds === "number" && c.seconds >= 0 ? Math.min(Math.trunc(c.seconds), 86_400) : null, callId: typeof c.call_id === "string" && isCanonicalUuid(c.call_id) ? c.call_id : null }];
    });
    out[m.id] = { calls: count(m.did_today.calls), answered: count(m.did_today.answered), interested: count(m.did_today.interested), minutes: count(m.did_today.minutes), last: last.slice(0, 3) };
  }
  return out;
}

export async function getMembers(token: string, tenantId: string): Promise<Record<string, MemberDay> | null> {
  if (!isCanonicalUuid(tenantId)) return null;
  try {
    return parseMembers(await apiRequest(`/v1/tenants/${tenantId}/ai-team/members`, token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}
