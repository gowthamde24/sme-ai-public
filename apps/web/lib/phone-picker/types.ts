/**
 * The number picker (owner, 28 Nov 2026; mock "Phone numbers"; C1's contract note reports/number-picker-contract-note.md): the owner picks their own business number from a list, like in the phone company's portal.
 * Rules of the screen: a number is always shown as `+91 XXXXX XXXXX`; there is NEVER a price here (ours or the phone company's); the words are plain (no "DID", no "channel"). The server decides everything (the plan,
 * the daily cap, the wallet); the screen only explains the reason in plain words.
 */
export const NUMBER_TYPES = ["mobile", "landline"] as const;
export type NumberType = (typeof NUMBER_TYPES)[number];
/** `kyc_pending` (C1, business-kyc.md: buy first, verify after): bought and attached with calls OFF, but the business is not verified yet, so the API refuses real calls to and from it until it is. */
export const NUMBER_STATES = ["getting_ready", "kyc_pending", "ready", "calls_off", "calls_on"] as const;
export type NumberState = (typeof NUMBER_STATES)[number];
/** A state word this screen does not know (a newer API) reads as `getting_ready`: never "ready" for a word we cannot explain, and never a row left out because it is new (18 Dec 2026). */
export const numberState = (v: unknown): NumberState => ((NUMBER_STATES as readonly unknown[]).includes(v) ? (v as NumberState) : "getting_ready");
/**
 * Why a number is still `getting_ready` (C1, 18 Dec 2026, "numbers finish by themselves"): `activation_pending` = bought and set up, the phone network is switching it on (can take hours); `setting_up` = we are still
 * finishing the set-up; `we_are_on_it` = our team is looking at it. A number is `calls_on` / `calls_off` only after a working call proved it, so the screen never says "ready" while it is getting ready. An unknown hint is null.
 */
export const READY_HINTS = ["activation_pending", "setting_up", "we_are_on_it"] as const;
export type ReadyHint = (typeof READY_HINTS)[number];
export const readyHint = (v: unknown): ReadyHint | null => ((READY_HINTS as readonly unknown[]).includes(v) ? (v as ReadyHint) : null);
/** Why the picker is off or a number cannot be added now (`409 numbers_unavailable`, `fields: ["reason"]`). */
export const UNAVAILABLE_REASONS = ["not_on_plan", "already_has_number", "paused", "wallet_low", "daily_limit", "kyc_required"] as const;
export type UnavailableReason = (typeof UNAVAILABLE_REASONS)[number];

/** A number for sale: `number` is +91 and ten digits, `display` is how it is drawn. */
export type PickNumber = { number: string; display: string; type: NumberType };
/** A number of the workspace and where it stands. */
/** `id`: the line's own id from the API (null while the number is still getting ready); "Release this number" needs it. */
export type OwnNumber = PickNumber & {
  state: NumberState;
  label: string | null;
  id?: string | null;
  /** only while `getting_ready`: why (null or absent = no reason given) */
  readyHint?: ReadyHint | null;
  /** C1's PR 1b: the monthly rent before GST in paise (49900 today); null or absent from an older API */
  monthlyPricePaise?: number | null;
  /** C1's PR 1b: paid until (ISO time), filled by the monthly rent job; null = not known yet, so no "renews on" line */
  paidUntil?: string | null;
  /** false = our support stopped renewing this number (C1's PR-3, `renews: false`, or the hint `renewal_stopped`): it stays on until `paidUntil` and is not charged again. Absent = renews (an older API says nothing). */
  renews?: boolean;
  /** C1's #1709 (app audit item 15): a real caller who rings this number reaches the assistant now. Absent = an older API or a value that is not true/false: the page as it was (never read as false) */
  takesRealCalls?: boolean;
};

/** Why a move did not happen: closed words, drawn in plain language by the screen (never the server's own text). `credits`: a further number's first month is taken from the credits and there are too few (C1's 402 `credits_needed`). */
export type Refusal = { ok: false; error: "invalid" | "forbidden" | "step_up" | "taken" | "unavailable" | "down" | "credits"; reason?: UnavailableReason };
export type SearchResult = { ok: true; numbers: PickNumber[]; page: number; more: boolean } | Refusal;
export type ClaimResult = { ok: true; number: OwnNumber } | Refusal;

const E164 = /^\+91\d{10}$/;
export const isNumber = (v: unknown): v is string => typeof v === "string" && E164.test(v);
export const isType = (v: unknown): v is NumberType => typeof v === "string" && (NUMBER_TYPES as readonly string[]).includes(v);
/** A line the workspace already has, as the API lists it: any telephone number (the database allows 8 to 15 digits), not only +91 and ten digits: a test line or a short local number must still be shown, never dropped. */
export const isLine = (v: unknown): v is string => typeof v === "string" && /^\+\d{8,15}$/.test(v);
/** The digits a number starts with: 1 to 6 digits, or nothing. */
export const isPrefix = (v: unknown): v is string => typeof v === "string" && /^\d{0,6}$/.test(v);

/** "+919876543210" -> "+91 98765 43210". Anything else is returned as it is (never guessed). */
export function displayNumber(number: string): string {
  return isNumber(number) ? `+91 ${number.slice(3, 8)} ${number.slice(8)}` : number;
}

/** The forwarding codes (standard GSM conditional forwarding: "when I do not answer"); `null` = no standard code to show, the text says where to look. */
export const COMPANIES = ["airtel", "vi", "bsnl", "jio"] as const;
export type Company = (typeof COMPANIES)[number];
/** "Calls are paused until your business is checked" (C1's #1709): ONLY the API's `takes_real_calls: false` on a number in the state `kyc_pending`; anything else keeps the page as it was. */
export const callsPaused = (n: OwnNumber | null | undefined): boolean => n?.takesRealCalls === false && n.state === "kyc_pending";
/** The number's setup is finished: nothing left to wait for (not getting ready, not waiting for the business check, and the API does not say that real calls are not taken yet). */
export const setupDone = (n: OwnNumber | null | undefined): boolean => !!n && n.state !== "getting_ready" && n.state !== "kyc_pending" && n.takesRealCalls !== false;
/** The code as a link the phone's dialler opens: `#` must be written %23 in a tel: address, or everything after it is lost. */
export const dialHref = (code: string): string => `tel:${code.replaceAll("#", "%23")}`;
export const forwardCode = (company: Company, number: string): { on: string; off: string } | null => (company === "jio" || !isNumber(number) ? null : { on: `**61*${number}#`, off: "##61#" });
