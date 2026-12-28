import { RESULTS, type Result } from "@/lib/qualification/types";
import { ApiContractError, apiRequest } from "./client";
import type { TestTone } from "@/lib/calls/test-call";
import { introduceToApi, parseIntroduceAs, type IntroduceAs } from "@/lib/talk-training/introduce";
import { CALL_BUCKETS, type CallBucket } from "@/lib/calls/buckets";
import { isCanonicalUuid } from "./crm";
import { parseCallBack, type CallBackField } from "@/lib/calls/call-back";
import { callerName, parseVisitAsked, type VisitAsked } from "@/lib/calls/visit-asked";

/**
 * Two calls of C1's Calls API (docs/contracts/calls.md; services/ai-api/app/telephony/routes.py), with the signed-in person's own token:
 *
 *   GET  /v1/tenants/{t}/calls/{id}          Owner, Admin, Sales: the call (who, the lead it belongs to, its short summary); the transcript is not read here
 *   POST /v1/tenants/{t}/calls/{id}/handled  Owner, Admin, Sales: a caller asked for a person and the team called back; the call leaves Today's "Needs you" (once; 404 for another workspace's call)
 */
const path = (tenantId: string, callId: string): string => {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/calls/${callId}`;
};
const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const shortText = (v: unknown, max: number): string | null => (typeof v === "string" && v.trim() !== "" && v.length <= max ? v.trim() : null);

/** What the "asked for a person" card needs of a call: the lead to call back from (null: the call has none) and the call's own short summary (English, the API's; shown in English only). */
export type CallBrief = { leadId: string | null; gist: string | null; /** The visit time the caller agreed on the call (C1 #354: `captured.visit_at`, one of the times offered), ISO; null when none. */ visitAt: string | null; /** "Book this visit" (C1, 22 Dec 2026): undefined = an older API (no button), null = the call asked for no visit. */ visitAsked?: VisitAsked | null; /** a real name the caller gave on the call (or the contact's), to prefill the name field; null when none */ name?: string | null };

export async function getCallBrief(token: string, tenantId: string, callId: string): Promise<CallBrief> {
  const json = await apiRequest(path(tenantId, callId), token);
  if (!isRecord(json) || json.id !== callId) throw new ApiContractError("Unexpected call body.");
  const at = isRecord(json.captured) ? json.captured.visit_at : null;
  const visitAsked = parseVisitAsked(json.visit_asked);
  return { leadId: typeof json.lead_id === "string" && isCanonicalUuid(json.lead_id) ? json.lead_id : null, gist: shortText(json.summary_short, 300), visitAt: typeof at === "string" && at.length <= 40 && !Number.isNaN(Date.parse(at)) ? at : null, ...(visitAsked !== undefined ? { visitAsked, name: callerName(json) } : {}) };
}


export async function markCallHandled(token: string, tenantId: string, callId: string): Promise<void> {
  await apiRequest(`${path(tenantId, callId)}/handled`, token, { method: "POST" });
}

/**
 * App v4 part 4: the Calls pages (docs/contracts/calls.md). `GET /calls` (live first, then finished, newest first; poll every `poll_after_s` while open), `GET /calls/{id}` (the summary, what was captured, the transcript for the Owner and
 * Admin only, the person's correction), `POST /calls/{id}/correction` ("Correct it": the AI's own summary and captured stay as they were) and `POST /calls/{id}/hang-up` (Owner, Admin). Checked field by field: a row that breaks the
 * contract is left out, never drawn wrong. The summary, the transcript and what was captured are personal data: shown to the people who may see them, never logged.
 */
export const CALL_STATES = ["queued", "ringing", "in_progress", "completed", "no_answer", "busy", "voicemail", "failed", "refused", "cancelled"] as const;
export type CallState = (typeof CALL_STATES)[number];
/** A call's state when READ: the ten words, or `unknown` for a word a newer API sent (the call is still listed, as "Needs a look", never dropped: owner, 17 Nov). */
export type CallStateRead = CallState | "unknown";
const OUTCOMES = ["positive", "negative", "unclear", "no_answer", "failed"] as const;
// visit_asked (C1, 22 Dec 2026): the call asked for a visit and none is linked; an older API sends visit_booked for both
const CATEGORIES = ["interested", "visit_booked", "visit_asked", "order_likely", "not_interested", "wrong_number", "wrong_person", "too_costly", "call_back_later", "already_bought", "do_not_call"] as const;
export type CallRow = {
  id: string;
  direction: "outbound" | "inbound";
  state: CallStateRead;
  live: boolean;
  who: string;
  purpose: string | null;
  language: string | null;
  createdAt: string;
  answeredAt: string | null;
  endedAt: string | null;
  elapsedS: number;
  outcome: (typeof OUTCOMES)[number] | null;
  category: (typeof CATEGORIES)[number] | null;
  summaryShort: string | null;
  refuseReason: string | null;
  leadId: string | null;
  sandbox: boolean;
  simulated: boolean;
  /** C1 #1709 (app audit 22 Dec, item 17): a test call ("Test call" label; left out of what Today counts). Only `true` counts; missing (an older API) = false, and `sandbox` still says it as before. */
  testCall?: boolean;
  /** C1 #1709 (item 18): answered and over in under about 5 seconds ("Hung up at once", outcome_code `quick_hangup`); never counted as completed or handled by the web. Only `true` counts; missing (an older API) = false. */
  quickHangup?: boolean;
  /** The API says the person can take this call over from the app (C1's `can_take_over`). Absent = false: nothing in the app offers Take over unless the API says it works for this call. */
  canTakeOver: boolean;
  /** Design system v6 (all optional: an API from before them leaves them null and the web derives the status and the sentence, lib/calls/status.ts). C1 adds `outcome_sentence` (one plain English sentence, at most 160 characters) and `status` (completed|transferred|no_answer|rejected|spam|live). */
  outcomeSentence: string | null;
  /** The closed word the sentence is made from (C1, 26 Nov 2026: live, refused_<reason>, state_<state>, handover, category_<category>, outcome_<outcome>, finished): the page words it in the person's language (`oc.<code>`), the English sentence is the last fallback. Null from an API that does not send it. */
  outcomeCode: string | null;
  status: CallStatusWord | null;
  /** `cost_paise` and `duration_s` are in the contract already (docs/contracts/calls.md); null when absent. */
  costPaise: number | null;
  durationS: number | null;
  endReason: string | null;
  /** Which of the business's numbers the call came in on, as the API labels it (masked, never a full number); the number dropdown of the Calls page is built from these. Absent until C1 sends it. */
  line: { id: string; label: string } | null;
  /** The job's own rule decided by code (C1's qualification.md): `qualified`, `rejected` or `unclear`, beside the outcome and never instead of it. Absent/null = no rule, or no conversation. */
  qualification?: Result | null;
  /** "Book this visit" (C1, 22 Dec 2026): absent (undefined) = an older API, nothing new is drawn; null = the call asked for no visit. */
  visitAsked?: VisitAsked | null;
  /** a real name for the caller (the API's `name`, else the captured name): prefills the name of "Book this visit"; null when none */
  name?: string | null;
};
/** `asked_person` and `cut_short` are C1's of 1 Dec 2026. `transferred` is only read, from an API of before: nothing hands a call to a person. */
export const CALL_STATUS_WORDS = ["completed", "asked_person", "cut_short", "transferred", "no_answer", "rejected", "spam", "live"] as const;
export type CallStatusWord = (typeof CALL_STATUS_WORDS)[number];
export type Captured = Readonly<Record<string, string>>;
export type Correction = { summary: string | null; captured: Captured; note: string | null; correctedAt: string };
/** A line of what was said; `textEn` = the same line in English (the API's `text_en`; null when the line is English or not translated yet). */
export type TranscriptLine = { who: "assistant" | "caller"; text: string; t: number; textEn: string | null };
export type CallDetail = CallRow & { /** The checked answers with their question words (Owner, Admin, Sales; absent or null = none, or the API is without it). */ answersLabelled?: LabelledAnswer[] | null; summary: string | null; endReason: string | null; captured: Captured; transcript: TranscriptLine[] | null; correction: Correction | null; /** C1's `call_back` (1 Dec 2026): the number of a caller who asked to be called back; undefined = the API did not send the field, null = no number kept. */ callBack?: CallBackField; /** The saved person of this call (27 Dec 2026); null = nobody is saved; undefined = the API did not send the field. */ contactId?: string | null; /** C1's `refusal_check` (docs/contracts/refusal-to-check.md, 27 Dec 2026): "did they ask not to be called?"; null or absent for nearly every call (and an API without it) */ refusalCheck?: RefusalCheck | null };
export type RefusalCheck = { state: "open" | "asked" | "fine"; /** which line of the transcript it is about (from 0); null = not known: the whole call is to be read */ line: number | null; /** true: no automatic call goes to this number now */ holdsCalls: boolean; /** C1 `calls_now`: held | listed | free | no_number; null = the API does not send it (older API: the screens say what they said before) */ callsNow: "held" | "listed" | "free" | "no_number" | "no_consent" | null; /** C1 `people` (28 Dec): the names of the saved people an answer is about (empty for an unsaved caller); with more than one, all are named beside the buttons and in the second question */ people: string[]; /** false for Sales: the state is shown, no buttons */ canAnswer: boolean; answeredAt: string | null };
/** One checked answer of a call to the job's own question (C1's `answers_labelled`, qualification.md): the owner's question words as they were AT THE CALL, the kind, the answer and (a number) its unit. Only the questions that got an answer. */
export type LabelledAnswer = { key: string; text: string; type: "choice" | "number" | "yesno" | "text"; value: string | number | boolean; unit: string | null };
export type CallsPage = { items: CallRow[]; nextCursor: string | null; pollAfterS: number };

const iso = (v: unknown): string | null => (typeof v === "string" && v.length <= 40 && !Number.isNaN(Date.parse(v)) ? v : null);
const oneOf = <T extends string>(v: unknown, list: readonly T[]): T | null => ((list as readonly unknown[]).includes(v) ? (v as T) : null);
const word = (v: unknown, max = 40): string | null => (typeof v === "string" && /^[a-z_]{1,40}$/.test(v) && v.length <= max ? v : null);
/** What was captured on a call: short facts by key ("visit_day": "Saturday"); keys are closed words, values short text (numbers are written as text). */
function captured(v: unknown): Captured {
  if (!isRecord(v)) return {};
  const out: Record<string, string> = {};
  for (const [k, x] of Object.entries(v).slice(0, 30)) {
    if (!/^[a-z][a-z0-9_]{0,39}$/.test(k)) continue;
    const text = typeof x === "number" ? String(x) : typeof x === "string" ? x.trim().slice(0, 200) : null;
    if (text) out[k] = text;
  }
  return out;
}
export function parseCallRow(r: unknown): CallRow | null {
  if (!isRecord(r) || typeof r.id !== "string" || !isCanonicalUuid(r.id)) return null;
  const createdAt = iso(r.created_at);
  if (!createdAt) return null;
  let state: CallStateRead | null = oneOf(r.state, CALL_STATES);
  if (!state) {
    console.warn(`Calls: a call with the unknown state "${String(r.state).slice(0, 40)}" is listed as "Needs a look"`);
    state = "unknown";
  }
  let direction = oneOf(r.direction, ["outbound", "inbound"] as const);
  if (!direction) {
    console.warn(`Calls: a call with the unknown direction "${String(r.direction).slice(0, 40)}" is listed as incoming`);
    direction = "inbound";
  }
  return {
    id: r.id,
    direction,
    state,
    live: r.live === true,
    who: shortText(r.who, 120) ?? "",
    purpose: word(r.purpose),
    language: typeof r.language === "string" && /^[a-z]{2}$/.test(r.language) ? r.language : null,
    createdAt,
    answeredAt: iso(r.answered_at),
    endedAt: iso(r.ended_at),
    elapsedS: typeof r.elapsed_s === "number" && r.elapsed_s >= 0 ? Math.min(Math.trunc(r.elapsed_s), 86_400) : 0,
    outcome: oneOf(r.outcome, OUTCOMES),
    category: oneOf(r.category, CATEGORIES),
    summaryShort: shortText(r.summary_short, 300),
    refuseReason: word(r.refuse_reason),
    leadId: typeof r.lead_id === "string" && isCanonicalUuid(r.lead_id) ? r.lead_id : null,
    sandbox: r.sandbox !== false,
    simulated: r.simulated === true,
    testCall: r.test_call === true,
    quickHangup: r.quick_hangup === true,
    canTakeOver: r.can_take_over === true,
    outcomeSentence: shortText(r.outcome_sentence, 160),
    outcomeCode: typeof r.outcome_code === "string" && /^[a-z][a-z_]{0,59}$/.test(r.outcome_code) ? r.outcome_code : null,
    status: oneOf(r.status, CALL_STATUS_WORDS),
    costPaise: typeof r.cost_paise === "number" && Number.isInteger(r.cost_paise) && r.cost_paise >= 0 && r.cost_paise <= 100_000_000 ? r.cost_paise : null,
    durationS: typeof r.duration_s === "number" && r.duration_s >= 0 ? Math.min(Math.trunc(r.duration_s), 86_400) : null,
    endReason: word(r.end_reason),
    qualification: oneOf(r.qualification, RESULTS),
    line: isRecord(r.line) && typeof r.line.id === "string" && /^[\w-]{1,64}$/.test(r.line.id) && shortText(r.line.label, 40) ? { id: r.line.id, label: shortText(r.line.label, 40) as string } : null,
    ...visitFields(r),
  };
}
/** `visit_asked` and the prefill name, only where the API sent `visit_asked` (an older API leaves both out). */
function visitFields(r: Record<string, unknown>): { visitAsked?: VisitAsked | null; name?: string | null } {
  const visitAsked = parseVisitAsked(r.visit_asked);
  return visitAsked === undefined ? {} : { visitAsked, name: callerName(r) };
}
export function parseCallsPage(json: unknown): CallsPage {
  if (!isRecord(json) || !Array.isArray(json.items)) throw new ApiContractError("Unexpected calls body.");
  const poll = typeof json.poll_after_s === "number" && json.poll_after_s >= 2 ? Math.min(json.poll_after_s, 60) : 5;
  return { items: json.items.map(parseCallRow).filter((r): r is CallRow => r !== null).slice(0, 100), nextCursor: iso(json.next_cursor), pollAfterS: poll };
}
function parseLabelled(v: unknown): LabelledAnswer[] | null {
  if (!Array.isArray(v)) return null;
  const out = v.flatMap((x): LabelledAnswer[] => {
    if (!isRecord(x) || typeof x.key !== "string" || !/^[a-z][a-z0-9_]{0,23}$/.test(x.key)) return [];
    const text = shortText(x.text, 160);
    const type = oneOf(x.type, ["choice", "number", "yesno", "text"] as const);
    const value = typeof x.value === "string" ? x.value.trim().slice(0, 120) : typeof x.value === "number" && Number.isFinite(x.value) ? x.value : typeof x.value === "boolean" ? x.value : null;
    if (!text || !type || value === null || value === "") return [];
    return [{ key: x.key, text, type, value, unit: type === "number" && typeof x.unit === "string" && x.unit.trim() !== "" ? x.unit.trim().slice(0, 12) : null }];
  });
  return out.length > 0 ? out.slice(0, 8) : null;
}
export function parseRefusalCheck(v: unknown): RefusalCheck | null {
  if (!isRecord(v) || (v.state !== "open" && v.state !== "asked" && v.state !== "fine")) return null;
  const line = typeof v.line === "number" && Number.isInteger(v.line) && v.line >= 0 && v.line < 10_000 ? v.line : null;
  return { state: v.state, line, holdsCalls: v.holds_calls === true, callsNow: v.calls_now === "held" || v.calls_now === "listed" || v.calls_now === "free" || v.calls_now === "no_number" || v.calls_now === "no_consent" ? v.calls_now : null, people: Array.isArray(v.people) ? v.people.filter((x): x is string => typeof x === "string" && x.trim() !== "").slice(0, 20).map((x) => x.slice(0, 200)) : [], canAnswer: v.can_answer === true, answeredAt: iso(v.answered_at) };
}
export function parseCallDetail(json: unknown, callId: string): CallDetail {
  const row = parseCallRow(json);
  if (!row || row.id !== callId || !isRecord(json)) throw new ApiContractError("Unexpected call body.");
  const transcript = Array.isArray(json.transcript)
    ? json.transcript.flatMap((x) => (isRecord(x) && (x.who === "assistant" || x.who === "caller") && typeof x.text === "string" && x.text.trim() !== "" ? [{ who: x.who as "assistant" | "caller", text: x.text.slice(0, 2000), t: typeof x.t === "number" && x.t >= 0 ? x.t : 0, textEn: typeof x.text_en === "string" && x.text_en.trim() !== "" && x.text_en.trim() !== x.text.trim() ? x.text_en.slice(0, 2000) : null }] : [])).slice(0, 500)
    : null;
  const c = isRecord(json.correction) ? json.correction : null;
  const correctedAt = c ? iso(c.corrected_at) : null;
  return {
    ...row,
    summary: shortText(json.summary, 1200),
    endReason: word(json.end_reason),
    captured: captured(json.captured),
    transcript,
    correction: c && correctedAt ? { summary: shortText(c.summary, 600), captured: captured(c.captured), note: shortText(c.note, 300), correctedAt } : null,
    ...("call_back" in json ? { callBack: parseCallBack(json.call_back) } : {}),
    answersLabelled: parseLabelled(json.answers_labelled),
    refusalCheck: parseRefusalCheck(json.refusal_check),
    ...("contact_id" in json ? { contactId: typeof json.contact_id === "string" && isCanonicalUuid(json.contact_id) ? json.contact_id : null } : {}),
  };
}

const callsBase = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/calls`;
};
export async function listCalls(token: string, tenantId: string, cursor?: string | null, bucket?: CallBucket | null): Promise<CallsPage> {
  const q = new URLSearchParams({ state: "all", limit: "50" });
  if (cursor && iso(cursor)) q.set("cursor", cursor);
  if (bucket && bucket !== "all" && (CALL_BUCKETS as readonly string[]).includes(bucket)) q.set("bucket", bucket);
  return parseCallsPage(await apiRequest(`${callsBase(tenantId)}?${q}`, token));
}

/**
 * The tabs of the Calls page (IA step 1, C1's docs/contracts/insights.md section 1): `GET /calls?bucket=` and `GET /calls/counts`. The buckets OVERLAP (an unanswered general incoming call is incoming, missed and other), so the counts are never added up. `test` is a sandbox or
 * simulated call; `other` has no sales or campaign purpose. A route the API does not have yet answers 404: the page then shows the plain list.
 */
export { CALL_BUCKETS, type CallBucket };
export type CallCounts = { buckets: Record<CallBucket, number>; statuses: Record<CallStatusWord, number> };
export function parseCallCounts(json: unknown): CallCounts {
  if (!isRecord(json) || !isRecord(json.buckets) || !isRecord(json.statuses)) throw new ApiContractError("Unexpected call counts.");
  const n = (v: unknown): number => {
    if (typeof v !== "number" || !Number.isSafeInteger(v) || v < 0) throw new ApiContractError("Unexpected call count.");
    return v;
  };
  const b = json.buckets;
  const s = json.statuses;
  return {
    buckets: { all: n(b.all), incoming: n(b.incoming), outgoing: n(b.outgoing), missed: n(b.missed), test: n(b.test), other: n(b.other) },
    // an API from before 1 Dec 2026 does not count the two new words: absent = 0 (a wrong number is still refused)
    statuses: { completed: n(s.completed), asked_person: n(s.asked_person ?? 0), cut_short: n(s.cut_short ?? 0), transferred: n(s.transferred), no_answer: n(s.no_answer), rejected: n(s.rejected), spam: n(s.spam), live: n(s.live) },
  };
}
/** How many calls are in each tab (Owner, Admin, Sales). Counts cover every call of the workspace, not one page. */
export async function getCallCounts(token: string, tenantId: string): Promise<CallCounts> {
  return parseCallCounts(await apiRequest(`${callsBase(tenantId)}/counts`, token));
}
/** The calls that are live now (`GET /calls?state=live`: ringing or on the line), for the live bar. */
export async function listLiveCalls(token: string, tenantId: string): Promise<CallsPage> {
  return parseCallsPage(await apiRequest(`${callsBase(tenantId)}?state=live&limit=10`, token));
}
export async function getCall(token: string, tenantId: string, callId: string): Promise<CallDetail> {
  return parseCallDetail(await apiRequest(path(tenantId, callId), token), callId);
}
/** "Correct it": a missing field keeps what is there, an empty one clears it. The answer is what is now kept. */
export type CorrectionIn = { summary?: string; captured?: Record<string, string>; note?: string };
export async function correctCall(token: string, tenantId: string, callId: string, body: CorrectionIn): Promise<Correction> {
  const json = await apiRequest(`${path(tenantId, callId)}/correction`, token, { method: "POST", body: JSON.stringify(body) });
  const at = isRecord(json) ? iso(json.corrected_at) : null;
  if (!isRecord(json) || !at) throw new ApiContractError("Unexpected correction body.");
  return { summary: shortText(json.summary, 600), captured: captured(json.captured), note: shortText(json.note, 300), correctedAt: at };
}
/** "Whisper" on a live call (Owner, Admin; docs/contracts/calls.md): only the assistant hears it, from its next sentence; 1 to 300 characters. 409 `call_not_here` when the call runs on another server or has ended. */
export async function whisperCall(token: string, tenantId: string, callId: string, text: string): Promise<void> {
  await apiRequest(`${path(tenantId, callId)}/whisper`, token, { method: "POST", body: JSON.stringify({ text }) });
}
export async function hangUpCall(token: string, tenantId: string, callId: string): Promise<void> {
  await apiRequest(`${path(tenantId, callId)}/hang-up`, token, { method: "POST" });
}

/**
 * The owner's test call (C1's PR #434, docs/contracts/calls.md "Place a test call"). `GET /calls/test-numbers` (Owner only, no-store; 503 `calls_unavailable` when this deployment places no calls) lists the phones that may be rung as
 * `{id, masked: "+91 ••••• 90129", label}`: the full number never reaches the browser. `POST /calls/place` takes the picked `to_id` (an unknown id is a 422: read the list again), the `language` and the `goal`; 202 `{call_id, state: "ringing"}`.
 * A call the gate refuses is 409 `call_not_allowed` with a closed `reason` (nothing is dialled); a provider failure is 502 `call_provider_failed`. The goal is kept by the API in memory only, so it is never read back.
 */
export type TestNumber = { id: string; masked: string; label: string | null };
export type TestNumbers = { items: TestNumber[]; /** What the form starts with (C1, 11 Nov): null = the API does not say */ defaultIntroduceAs: IntroduceAs | null };
export async function listTestNumbers(token: string, tenantId: string): Promise<TestNumbers> {
  const json = await apiRequest(`${callsBase(tenantId)}/test-numbers`, token);
  if (!isRecord(json) || !Array.isArray(json.items)) throw new ApiContractError("Unexpected test numbers body.");
  const items = json.items.flatMap((x) => (isRecord(x) && typeof x.id === "string" && /^[0-9a-f]{8,64}$/.test(x.id) && typeof x.masked === "string" && x.masked.length <= 24 && /^[+\d\s\u2022-]+$/u.test(x.masked) ? [{ id: x.id, masked: x.masked, label: shortText(x.label, 40) }] : [])).slice(0, 20);
  // C1's PR #457 adds the form's default way of introducing itself (the owner's saved choice, else their first name, else the business); an API that does not send it (or sends something odd) gives null
  const defaultIntroduceAs = json.default_introduce_as === undefined || json.default_introduce_as === null ? null : parseIntroduceAs(json.default_introduce_as);
  return { items, defaultIntroduceAs };
}
/** `goal: null` is the line check: no goal is sent, and the call is always in English (the API says so). */
export type PlaceTestCallIn = { toId: string; language: "en" | "te" | "kn" | "hi"; goal: string | null; /** "Introduce as" for this call only (C1, 11 Nov): absent = the saved setting. Only sent where the API has the field. */ introduceAs?: IntroduceAs | null; /** The tone (C1 adds `tone` to the place call; sent only when chosen, and only with TEST_CALL_TONE on) */ tone?: TestTone };
export async function placeTestCall(token: string, tenantId: string, body: PlaceTestCallIn): Promise<{ callId: string }> {
  const json = await apiRequest(`${callsBase(tenantId)}/place`, token, { method: "POST", body: JSON.stringify({ ...(body.goal === null ? { to_id: body.toId, language: "en" } : { to_id: body.toId, language: body.language, goal: body.goal }), ...(body.introduceAs ? { introduce_as: introduceToApi(body.introduceAs) } : {}), ...(body.tone ? { tone: body.tone } : {}) }) });
  if (!isRecord(json) || typeof json.call_id !== "string" || !isCanonicalUuid(json.call_id) || json.state !== "ringing") throw new ApiContractError("Unexpected place body.");
  return { callId: json.call_id };
}
