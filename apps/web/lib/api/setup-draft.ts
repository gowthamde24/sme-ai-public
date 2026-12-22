import type { Week, Weekday } from "./assistant-knows";
import { ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * "Talk once, confirm" (22 Dec 2026): the owner describes the business once, the API drafts answers (`POST /ai-assistant/setup/draft`, saves nothing) and each one is saved only when the owner confirms it (`POST /ai-assistant/setup/confirm`).
 * THE ONE FILE that knows the wire shape. Read tolerantly: a field we do not know is ignored and one odd answer is dropped (the screen then asks it as "not told yet") without losing the rest. Nothing is filled in here: a day the API did not
 * name is not taken as closed. SERVER ONLY, with the person's own token; a client screen takes only the types. The text and the file are the owner's own words: never logged.
 */
export const SETUP_FIELDS = ["name", "town", "address_line", "hours", "items", "price_ranges", "prices", "never_promise", "call_back_person"] as const;
export type SetupField = (typeof SETUP_FIELDS)[number];
export type PriceRange = { name: string; from_paise: number; up_to_paise: number };
export type Price = { name: string; paise: number };
export type SetupValues = { name: string; town: string; address_line: string; hours: Week; items: { name: string }[]; price_ranges: PriceRange[]; prices: Price[]; never_promise: string[]; call_back_person: string };
export type SetupValue = SetupValues[SetupField];
/** `words`: the owner's own words the answer came from; null when the API gave none. */
export type SetupAnswer = { [F in SetupField]: { field: F; value: SetupValues[F]; words: string | null } }[SetupField];
/** `itemsCut`: the owner named more things than a list holds and only the first ones are in `answers` (C1's `items_cut`, sent only when true); left out otherwise, and for an API that does not send it. */
/** `itemsTotal` (C1 #1709): how many things passed the checks before the cut at 50, only with `itemsCut` (a lower bound, always more than 50); absent = not said. `ownerOnly` (C1 #1709): the fields this person's role cannot save (the Owner: none); absent = an older API (the confirm's `forbidden_field` still says it). */
export type SetupDraft = { draftId: string; answers: SetupAnswer[]; missing: SetupField[]; itemsCut?: true; itemsTotal?: number; ownerOnly?: SetupField[] };
export const SAVED_WHERE = ["profile", "visit_hours", "sell_list", "talk_training"] as const;
export type SavedWhere = (typeof SAVED_WHERE)[number];

const LIST_MAX = 50;
const PAISE_MAX = 10_000_000_000;
const WORDS_MAX = 1000;
const DAYS: readonly Weekday[] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
/** The API's own lengths (its `VALUE_SHAPES` and draft rules, PR #1694); the edit boxes keep to the same numbers (components/v2/app/setup/onego/logic.ts, a test holds them equal). */
const line = (max: number, min = 1) => (v: unknown): string | null => (typeof v === "string" && v.trim().length >= min && v.trim().length <= max ? v.trim() : null);
const itemName = line(120);
const paise = (v: unknown): v is number => typeof v === "number" && Number.isSafeInteger(v) && v > 0 && v <= PAISE_MAX;
const OPEN = /^([01]\d|2[0-3]):[0-5]\d$/;
const CLOSE = /^(([01]\d|2[0-3]):[0-5]\d|24:00)$/;
export const isSetupField = (v: unknown): v is SetupField => (SETUP_FIELDS as readonly unknown[]).includes(v);

/** The good rows of a list; null when there is none. */
function rows<T>(v: unknown, max: number, read: (x: unknown) => T | null): T[] | null {
  if (!Array.isArray(v)) return null;
  const good = v.map(read).filter((x): x is T => x !== null).slice(0, max);
  return good.length > 0 ? good : null;
}

/** All seven days must be there: null = closed, but a day that is not named is not known, so the whole answer is not used. */
function week(v: unknown): Week | null {
  if (!isRec(v)) return null;
  const out: Partial<Week> = {};
  for (const d of DAYS) {
    const h = v[d];
    if (h === null) out[d] = null;
    else if (isRec(h) && typeof h.open === "string" && OPEN.test(h.open) && typeof h.close === "string" && CLOSE.test(h.close) && h.open < h.close) out[d] = { open: h.open, close: h.close };
    else return null;
  }
  return DAYS.every((d) => out[d] === null) ? null : (out as Week);
}

const READ: { [F in SetupField]: (v: unknown) => SetupValues[F] | null } = {
  name: line(120),
  town: line(80, 2),
  address_line: line(160, 3),
  call_back_person: line(40),
  hours: week,
  items: (v) => rows(v, LIST_MAX, (x) => { const name = isRec(x) ? itemName(x.name) : null; return name ? { name } : null; }),
  never_promise: (v) => rows(v, 20, line(80, 2)),
  price_ranges: (v) => rows(v, LIST_MAX, (x) => { const name = isRec(x) ? itemName(x.name) : null; return name && isRec(x) && paise(x.from_paise) && paise(x.up_to_paise) && x.from_paise <= x.up_to_paise ? { name, from_paise: x.from_paise, up_to_paise: x.up_to_paise } : null; }),
  prices: (v) => rows(v, LIST_MAX, (x) => { const name = isRec(x) ? itemName(x.name) : null; return name && isRec(x) && paise(x.paise) ? { name, paise: x.paise } : null; }),
};

/** A value as the API may be sent it, or null. A list with one bad row is refused whole: what the owner confirmed is never made shorter in silence. */
export function exactValue(field: SetupField, value: unknown): SetupValue | null {
  const read = READ[field](value);
  return Array.isArray(read) && read.length !== (value as unknown[]).length ? null : read;
}

/** null = not a draft at all (no draft id). */
export function parseSetupDraft(json: unknown): SetupDraft | null {
  if (!isRec(json) || typeof json.draft_id !== "string" || json.draft_id === "") return null;
  const answers: SetupAnswer[] = [];
  for (const a of Array.isArray(json.answers) ? json.answers : []) {
    if (!isRec(a) || !isSetupField(a.field)) continue;
    const field = a.field;
    const value = READ[field](a.value);
    if (value === null || answers.some((x) => x.field === field)) continue;
    const words = typeof a.words === "string" && a.words.trim() !== "" ? a.words.trim().slice(0, WORDS_MAX) : null;
    answers.push({ field, value, words } as SetupAnswer);
  }
  const told = new Set<SetupField>(answers.map((a) => a.field));
  const missing = Array.isArray(json.missing) ? [...new Set(json.missing.filter(isSetupField))].filter((f) => !told.has(f)) : [];
  // (only with the items it speaks of: a cut list that was dropped as odd has nothing to say "some were left out" about)
  const cut = json.items_cut === true && told.has("items");
  const total = json.items_total;
  const owner = Array.isArray(json.owner_only) ? { ownerOnly: [...new Set(json.owner_only.filter(isSetupField))] } : {};
  const draft: SetupDraft = { draftId: json.draft_id, answers, missing, ...owner };
  return cut ? { ...draft, itemsCut: true, ...(typeof total === "number" && Number.isSafeInteger(total) && total > LIST_MAX ? { itemsTotal: total } : {}) } : draft;
}

/** What a confirm saved. `skipped` (C1 #1710, only when set): how many entries of a list were left out because another of the shop's lists already has that name (for prices: the new price was NOT written); absent = none, or an older API. */
export type SetupSaved = { where: SavedWhere | null; skipped?: number };
const LISTS: readonly SetupField[] = ["items", "prices", "price_ranges"];

/** Saved only when the API says `saved: true` for this very field. `items_skipped` is read tolerantly (a whole number above 0 on a list's answer, else left out); `left_empty` (who calls back: nothing written) needs nothing here. */
export function parseSetupSaved(json: unknown, field: SetupField): SetupSaved | null {
  if (!isRec(json) || json.saved !== true || json.field !== field) return null;
  const n = json.items_skipped;
  const skipped = LISTS.includes(field) && typeof n === "number" && Number.isSafeInteger(n) && n > 0 ? { skipped: Math.min(n, 100_000) } : {};
  return { where: SAVED_WHERE.find((w) => w === json.where) ?? null, ...skipped };
}

/** Why it did not work, as a closed word; the sentence is `og.err.<word>`. The API's own text is never shown. */
export const REFUSALS = ["draft_expired", "file_unreadable", "file_too_large", "file_too_long", "file_type", "vision_unavailable", "not_for_schools", "model_unavailable", "rate_limited", "run_limit_reached", "waiting_for_whatsapp", "workspace_read_only", "nothing_found", "too_many", "forbidden", "forbidden_field", "mfa_required", "signed_out", "invalid", "unavailable", "failed"] as const;
export type Refusal = (typeof REFUSALS)[number];
export const isRefusal = (v: unknown): v is Refusal => (REFUSALS as readonly unknown[]).includes(v);
const SAME_AS: Record<string, Refusal> = { sheet_refused: "file_unreadable", model_busy: "model_unavailable", ai_paused_until: "model_unavailable", validation_error: "invalid" };

/** An error of a draft or a confirm as its closed word; a code nobody knows is told by its status, else the general "failed": only a refusal that names the role says "ask the owner". An expired sign-in is the caller's to handle first. */
export function refusalOf(error: unknown): Refusal {
  if (!(error instanceof ApiRequestError)) return "failed";
  if (isRefusal(error.code)) return error.code;
  if (Object.hasOwn(SAME_AS, error.code)) return SAME_AS[error.code];
  if (error.code === "talk_training_invalid" && error.reason === "too_many_never_say") return "too_many"; // (counted by the API with what is saved already)
  if (error.status === 413) return "file_too_large";
  if (error.status === 429) return "rate_limited";
  if (error.status === 400 || error.status === 422) return "invalid";
  return "failed";
}

/**
 * A draft's error as its closed word. 404 = an older API without the draft (the setup page then hides the "one go" start and the step-by-step questions stay as they were); a confirm's 404 is a draft id that is not
 * there (`draft_expired`, its caller's), never this.
 */
export function draftRefusalOf(error: unknown): Refusal {
  return error instanceof ApiRequestError && error.status === 404 ? "unavailable" : refusalOf(error);
}

export type DraftInput = { language: "te" | "en" | "hi" | "kn" } & ({ kind: "text"; text: string } | { kind: "file"; filename: string; contentBase64: string });

const at = (tenantId: string, step: "draft" | "confirm"): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/ai-assistant/setup/${step}`;
};

export async function draftSetup(token: string, tenantId: string, input: DraftInput): Promise<SetupDraft> {
  const body = input.kind === "text" ? { kind: "text", text: input.text, language: input.language } : { kind: "file", filename: input.filename, content_base64: input.contentBase64, language: input.language };
  const draft = parseSetupDraft(await apiRequest(at(tenantId, "draft"), token, { method: "POST", body: JSON.stringify(body) }));
  if (!draft) throw new ApiContractError("setup draft");
  return draft;
}

export async function confirmSetup(token: string, tenantId: string, input: { draftId: string; field: SetupField; value: SetupValue }): Promise<SetupSaved> {
  const saved = parseSetupSaved(await apiRequest(at(tenantId, "confirm"), token, { method: "POST", body: JSON.stringify({ draft_id: input.draftId, field: input.field, value: input.value }) }), input.field);
  if (!saved) throw new ApiContractError("setup confirm");
  return saved;
}
