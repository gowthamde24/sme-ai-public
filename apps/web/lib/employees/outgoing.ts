/**
 * An employee that calls people the owner chose (C1's docs/contracts/outgoing-employee.md, 1 Dec 2026; contract first, the API is not written yet). The codes here are the API's closed words; the screen's words are `emp.calls.*`.
 * CALLING RULE (planner, 1 Dec 2026): these calls pass the same gate as any automatic call. The tick on this screen is only the recorded agreement: whether a person is `ready` is the API's answer alone, never worked out here.
 */
export const GOAL_MIN = 3;
export const GOAL_MAX = 300;
export const PERSON_NAME_MAX = 80;
export const AGREEMENT_WORDS_MAX = 300;

export const HOW_AGREED = ["in_person", "phone", "message", "form"] as const;
export type HowAgreed = (typeof HOW_AGREED)[number];
export type Agreement = { readonly how: HowAgreed | null; readonly agreedOn: string | null; readonly words: string | null };
export const NO_AGREEMENT: Agreement = { how: null, agreedOn: null, words: null };

/** The contract's reasons a person is not called; a reason this screen does not know is "other" (the calling rules may name more), and such a person is never drawn as ready. */
export const BLOCKED_WHY = ["no_agreement", "do_not_call", "no_phone", "not_indian_number", "other"] as const;
export type BlockedWhy = (typeof BLOCKED_WHY)[number];
export const CALL_REPLIES = ["yes", "no", "maybe", "unclear"] as const;
export type CallReply = (typeof CALL_REPLIES)[number];
export const CALL_STATES = ["waiting", "called", "no_answer"] as const;
export type CallState = (typeof CALL_STATES)[number];
export type CallResult = { readonly state: CallState; readonly reply: CallReply | null; readonly note: string | null; readonly at: string | null };

export type CallPerson = { readonly id: string; readonly contactId: string | null; readonly name: string; readonly phoneHint: string | null; readonly agreement: Agreement | null; readonly ready: boolean; readonly blocked: BlockedWhy | null; readonly result: CallResult | null };
export type CallList = { readonly people: readonly CallPerson[]; /** false = "Calling is not switched on yet" */ readonly callingOn: boolean; readonly hours: { readonly from: string; readonly to: string } };

/** The closed refusals of these routes (`emp.calls.err.*` for the first seven; the rest are the employee pages' own `emp.err.*`). */
export const CALL_OWN_REFUSALS = ["too_short", "too_long", "not_allowed", "not_indian_number", "outbound_off", "nobody_ready", "mfa_required"] as const;
export const CALL_SHARED_REFUSALS = ["validation_error", "forbidden", "not_found", "rate_limited", "unavailable"] as const;
export type CallRefusal = (typeof CALL_OWN_REFUSALS)[number] | (typeof CALL_SHARED_REFUSALS)[number];
export type CallDone<T> = { readonly ok: true; readonly data: T } | { readonly ok: false; readonly error: CallRefusal };
export const callRefusalKey = (error: CallRefusal): string => ((CALL_OWN_REFUSALS as readonly string[]).includes(error) ? `emp.calls.err.${error}` : `emp.err.${error}`);

/** What the owner typed as a phone number, as the API takes it: an Indian mobile written any usual way becomes +91XXXXXXXXXX; anything else is sent as typed (the API says if it is not one it may phone). */
export function indianMobile(typed: string): string {
  const t = typed.trim().replace(/[\s().-]/g, "");
  const m = /^(?:\+?91|0)?([6-9]\d{9})$/.exec(t);
  return m ? `+91${m[1]}` : t;
}

/** A recorded agreement is complete only with how and the day; a day that is not a real day, is after `today` (YYYY-MM-DD, India) or is more than a year before it, is not accepted. */
export function agreementProblem(a: Agreement, today: string): "incomplete" | null {
  if (a.how === null && a.agreedOn === null) return null; // listed, not called
  if (a.how === null || a.agreedOn === null || !/^\d{4}-\d{2}-\d{2}$/.test(a.agreedOn) || a.agreedOn > today) return "incomplete";
  const d = new Date(`${a.agreedOn}T00:00:00Z`);
  if (Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== a.agreedOn) return "incomplete";
  // C1, 2 Dec 2026 (after the independent review): an agreement older than 365 days is asked for again
  return (Date.parse(`${today}T00:00:00Z`) - d.getTime()) / 86_400_000 > 365 ? "incomplete" : null;
}
export const todayInIndia = (now: Date = new Date()): string => new Date(now.getTime() + 330 * 60_000).toISOString().slice(0, 10);

/** SEND `OUTGOING_CALL_SCREENS=mock`: made-up people for looking at the screen, labelled "Simulated" there; nothing can be changed in it. */
export const SAMPLE_CALL_LIST: CallList = {
  callingOn: false,
  hours: { from: "10:00", to: "21:00" },
  people: [
    { id: "00000000-0000-4000-8000-000000000001", contactId: null, name: "Sample person 1", phoneHint: "••••0001", agreement: { how: "in_person", agreedOn: "2026-11-30", words: null }, ready: true, blocked: null, result: null },
    { id: "00000000-0000-4000-8000-000000000002", contactId: null, name: "Sample person 2", phoneHint: "••••0002", agreement: null, ready: false, blocked: "no_agreement", result: null },
    { id: "00000000-0000-4000-8000-000000000003", contactId: null, name: "Sample person 3", phoneHint: "••••0003", agreement: { how: "message", agreedOn: "2026-11-20", words: null }, ready: false, blocked: "other", result: null },
  ],
};
