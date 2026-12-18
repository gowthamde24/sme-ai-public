/**
 * The Do-Not-Call list (JOBS, mock 08 part 2; contract section 6, FINAL 1.0): the numbers the assistant never calls or messages. The API sends a MASKED number (the web never holds the whole number of a person who said STOP), a reason CODE and a date;
 * the sentences are ours (`jobs.dnc.*`). Pure: no request, safe in the browser.
 */
/** `support_complaint` (C1's PR-4, 18 Dec 2026; the API's word is `stack19_complaint`, renamed by the parser so no brand name sits in v2 source or the string store): our support added the number after a complaint to us; like every entry the owner did not add, the shop cannot remove it (SM986). */
export const DNC_REASONS = ["stop_whatsapp", "asked_on_call", "added_by_owner", "other", "support_complaint"] as const;
export type DncReason = (typeof DNC_REASONS)[number];

/** How a stop was lifted (`history[].how`, the closed list of the contract): the customer wrote that they want contact, the owner recorded the customer's yes, or the customer ticked the box on a form. Each has its own sentence (`jobs.dnc.history.<how>`). */
export const DNC_HOWS = ["customer_message", "owner_recorded_yes", "form_tick"] as const;
export type DncHow = (typeof DNC_HOWS)[number];
/** One time the stop was lifted: when and how it was given. */
export type DncHistory = { at: string; how: DncHow };
/**
 * `addedBy` is the display name of the person who added an owner-added number. A LIFTED entry leaves the list: only `GET /do-not-call?include=lifted` returns it, with `state: "lifted"` and its `history`
 * (an entry that is on the list is `state: "active"` and has no history).
 */
export type DncState = "active" | "lifted";
export type DncEntry = { id: string; phoneMasked: string; reason: DncReason; at: string; state: DncState; addedBy: string | null; history: readonly DncHistory[] };

/** Only a number the owner added may be removed; STOP from the customer and the legal or complaint rule stay (a lifted STOP is the customer's to do). */
export const dncRemovable = (e: Pick<DncEntry, "reason">): boolean => e.reason === "added_by_owner";
export type DncPage = { items: DncEntry[]; count: number; nextCursor: string | null };

export const dncHowKey = (h: DncHow): string => `jobs.dnc.history.${h}`;
export const dncReasonKey = (r: DncReason): string => `jobs.dnc.reason.${r}`;

/** The number as the API takes it: `+91` and ten digits starting with 6 to 9 (an Indian mobile). Accepts what people type: spaces, dashes, a leading 0, 91 or +91. null = not an Indian mobile number. */
export function indianMobile(typed: string): string | null {
  const digits = typed.replace(/[\s\-().]/g, "");
  if (!/^\+?\d+$/.test(digits)) return null;
  const only = digits.replace(/^\+/, "");
  const ten = only.length === 10 ? only : only.length === 11 && only.startsWith("0") ? only.slice(1) : only.length === 12 && only.startsWith("91") ? only.slice(2) : null;
  if (digits.startsWith("+") && !only.startsWith("91")) return null;
  return ten !== null && /^[6-9]\d{9}$/.test(ten) ? `+91${ten}` : null;
}

/** "+91 98480 ••• 21": the first five digits and the last two, as the list shows a number. */
export function maskIndianMobile(e164: string): string {
  const d = e164.replace(/\D/g, "").slice(-10);
  return `+91 ${d.slice(0, 5)} ••• ${d.slice(-2)}`;
}

/** What a masked number from the API may look like: digits, plus, spaces and the mask signs; anything else is not drawn. */
export const isMaskedNumber = (v: string): boolean => v.length >= 4 && v.length <= 32 && /^[+\d\s•*xX\-]+$/.test(v);
