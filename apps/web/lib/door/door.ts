/**
 * The real-data door, option A (owner, 14 Dec 2026; C1's docs/contracts/real-data-door.md; words: reports/door-statements-14dec.md). A new workspace takes only made-up test people until its Owner ticks four statements;
 * then the door opens at once. The four statements' WORDS live here (en/te/hi/kn, i18n key `door.s1`..`door.s4`); the database holds only the VERSION they carry: DOOR_VERSION must equal the version the operator recorded
 * (`app.operator_set_platform_door(..., version)`), or the web shows no ticks (its words would not be the ones in force).
 */
export const DOOR_VERSION = "2026-12-14";

export type DoorState = {
  open: boolean;
  available: boolean;
  statementsVersion: string | null;
  acceptedVersion: string | null;
  acceptedAt: string | null;
  needsSpecialReview: boolean;
  canAccept: boolean;
};

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const strOrNull = (v: unknown): string | null | undefined => (v === null || v === undefined ? null : typeof v === "string" ? v : undefined);

/** The API's answer, strictly: anything not of the contract's shape is null (the caller then shows nothing; the database still enforces the door). */
export function parseDoor(json: unknown): DoorState | null {
  if (!isRec(json)) return null;
  const { open, available, needs_special_review, can_accept } = json;
  if (typeof open !== "boolean" || typeof available !== "boolean" || typeof needs_special_review !== "boolean" || typeof can_accept !== "boolean") return null;
  const sv = strOrNull(json.statements_version);
  const av = strOrNull(json.accepted_version);
  const at = strOrNull(json.accepted_at);
  if (sv === undefined || av === undefined || at === undefined) return null;
  return { open, available, statementsVersion: sv, acceptedVersion: av, acceptedAt: at, needsSpecialReview: needs_special_review, canAccept: can_accept };
}

/** What the box shows: nothing when open or not offered; the review sentence; "ask the Owner" for others; the four ticks for the Owner when the words in force are ours. */
export type DoorView = "hidden" | "review" | "ask_owner" | "ticks" | "words_new";
export function doorView(door: DoorState | null, role: string): DoorView {
  if (!door || door.open || !door.available) return "hidden";
  if (door.needsSpecialReview) return "review";
  if (role !== "owner") return "ask_owner";
  if (door.statementsVersion !== DOOR_VERSION) return "words_new"; // the operator recorded other words than this build carries: say "later", never show stale words to tick
  return door.canAccept ? "ticks" : "hidden";
}

/** What happened after a press (`?door=` on the page; our words, never the API's). */
export const DOOR_ANSWERS = ["done", "need_all", "words_changed", "review", "unavailable", "owner_only", "failed"] as const;
export type DoorAnswer = (typeof DOOR_ANSWERS)[number];
export const doorAnswer = (v: unknown): DoorAnswer | null => (typeof v === "string" && (DOOR_ANSWERS as readonly string[]).includes(v) ? (v as DoorAnswer) : null);
export function answerOfRefusal(status: number, code: string | undefined): DoorAnswer {
  if (status === 403) return "owner_only";
  if (status === 422) return "need_all";
  if (code === "door_words_changed") return "words_changed";
  if (code === "door_review_required") return "review";
  if (code === "door_unavailable") return "unavailable";
  return "failed";
}
