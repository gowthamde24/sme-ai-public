/**
 * The state of the business's assistant (owner, 13 Nov 2026): Not live, In training (the owner has started the setup), Live. Only a business name and a connected phone number are needed to go live; everything else has a working default. Pure: no fetch, no React.
 */
/** `paused` (C1, 28 Nov 2026, additive): switched off by the Owner's Pause or by Stack19 support (then `held_by_support`). Not the same as never started. */
export const STATES = ["not_live", "in_training", "live", "paused"] as const;
export type AssistantState = (typeof STATES)[number];
/** What is still needed to go live (the API's closed words). */
export const MISSING = ["business_name", "phone_number"] as const;
export type Missing = (typeof MISSING)[number];
/** The parts that still use the defaults (the tabs of My assistant show "Using defaults"). */
export const PARTS = ["knowledge", "voice", "rules"] as const;
export type Part = (typeof PARTS)[number];

/**
 * Where the business's phone number stands (C1's PR 1b, 18 Dec 2026, `phone_number_state`): `none` = no number and nothing being bought; `getting_ready` = being bought or set up, or not proven by a working call
 * yet; `ready` = a working call proved it (or the shop's own older number, or an active WhatsApp account). The phone step of day one is done only when it is `ready`.
 */
export const PHONE_STATES = ["none", "getting_ready", "ready"] as const;
export type PhoneNumberState = (typeof PHONE_STATES)[number];

export type AssistantStatus = {
  state: AssistantState;
  canGoLive: boolean;
  missing: Missing[];
  usingDefaults: Part[];
  /** Stack19 support paused it: the owner cannot switch it on from here. */
  heldBySupport?: boolean;
  /** absent from an older API (then the phone step follows `missing` as before); a word we do not know reads as `getting_ready` (never done on a guess) */
  phoneNumberState?: PhoneNumberState;
};

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
export const isState = (v: unknown): v is AssistantState => typeof v === "string" && (STATES as readonly string[]).includes(v);

/** C1's answer, checked: an odd shape is no status (the menu then shows no badge). */
export function parseStatus(json: unknown): AssistantStatus | null {
  if (!isRec(json) || !isState(json.state) || typeof json.can_go_live !== "boolean" || !Array.isArray(json.missing)) return null;
  const missing = json.missing.filter((m): m is Missing => (MISSING as readonly unknown[]).includes(m));
  if (missing.length !== json.missing.length) return null;
  const using = Array.isArray(json.using_defaults) ? json.using_defaults.filter((p): p is Part => (PARTS as readonly unknown[]).includes(p)) : [];
  const phone = json.phone_number_state === undefined ? undefined : (PHONE_STATES as readonly unknown[]).includes(json.phone_number_state) ? (json.phone_number_state as PhoneNumberState) : "getting_ready";
  return { state: json.state, canGoLive: json.can_go_live, missing, usingDefaults: using, ...(json.held_by_support === true ? { heldBySupport: true } : {}), ...(phone ? { phoneNumberState: phone } : {}) };
}
