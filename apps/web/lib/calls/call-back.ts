/**
 * The number of someone who asked to be called back (C1's docs/contracts/caller-number.md, 1 Dec 2026). The API sends `call_back` as `null` or
 * `{ phone, on_do_not_call, expires_at }`: on the call (`GET /calls/{id}`) and on Today's person_requested, visit_requested and follow_up_owed items,
 * for the Owner, Admin and Sales only. It is a stranger's phone number: it is shown to the people who may see it, never logged, never put in an
 * address, a title or an error text. An answer that is not exactly that shape counts as "no number" (the page still draws).
 */
export type CallBack = { phone: string; onDoNotCall: boolean; expiresAt: string; /** nobody could help this caller (they hung up, or could not get through): kept 7 days, not 14 */ hungUp?: true };

/** A number the way the API keeps it: + and 8 to 15 digits. Anything else is not drawn as a number. */
const PHONE = /^\+[1-9]\d{7,14}$/;

export function parseCallBack(raw: unknown): CallBack | null {
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return null;
  const r = raw as Record<string, unknown>;
  if (typeof r.phone !== "string" || !PHONE.test(r.phone)) return null;
  if (typeof r.expires_at !== "string" || r.expires_at.length > 40 || Number.isNaN(Date.parse(r.expires_at))) return null;
  return { phone: r.phone, onDoNotCall: r.on_do_not_call === true, expiresAt: r.expires_at, ...(r.why === "hung_up" || r.why === "not_through" ? { hungUp: true as const } : {}) };
}

/** The `tel:` address of a number (only ever built from a number that passed `parseCallBack`). */
export const telHref = (phone: string): string => `tel:${phone}`;

/** The number for reading: "+91 98765 43210" for an Indian number, else as kept. */
export function phoneForReading(phone: string): string {
  const m = /^\+91(\d{5})(\d{5})$/.exec(phone);
  return m ? `+91 ${m[1]} ${m[2]}` : phone;
}

/**
 * Whether the screens draw a call-back box at all. `undefined` = the API did not send the field (an API from before it, or a role that may not see it): nothing is drawn.
 * `null` = the API says there is no number: the line "No number" is drawn, but only where the call raised a to-do (Today's items always did; a call page only when it did).
 */
export type CallBackField = CallBack | null | undefined;

/** Why a "hung_up" item is on Today: `ref` = "<hung_up|not_through>|<seconds on the line>|<how many calls>". null = not that shape (the card shows the API's own sentence). */
export function parseHungUp(ref: string | undefined): { through: boolean; seconds: number; calls: number } | null {
  const m = /^(hung_up|not_through)\|(\d{1,5})\|(\d{1,3})$/.exec(ref ?? "");
  return m ? { through: m[1] === "hung_up", seconds: Math.max(1, Number(m[2])), calls: Math.max(1, Number(m[3])) } : null;
}
