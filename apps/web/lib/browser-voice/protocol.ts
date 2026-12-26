import { parseBackground, type CallBackground } from "./background";
import { readChatCard } from "@/lib/api/lead-finder-card";
import type { ConfirmAction } from "@/lib/api/turns";
import { languageTag, parseWhen } from "@/lib/api/plan-when";
import { parsePlanExtras } from "@/lib/api/plan-extras";
import type { LeadFinderCard } from "@/lib/lead-finder/types";

import { IN_RATE, isVoiceLang, OUT_RATE, VOICE_LANGS, type VoiceLang } from "./langs";

/**
 * "Talk to your assistant" in the browser (job DV, C1's contract-browser-voice.md, ADR 0118): the messages of the WebSocket `wss://<api>/v1/tenants/{id}/voice-chat`, checked as they arrive (the API's words are untrusted text and are drawn as plain text),
 * and the closed words for every refusal. Text frames are JSON; binary frames are audio (to the API: PCM 16-bit little-endian, 16 kHz, mono; from it: PCM 16-bit LE, 24 kHz, mono).
 */
// mr (6 Nov, C1 #355): the chat pill offers it; Live talk answers a Marathi speaker in Hindi until there are Marathi voices (C1's M2). The languages and the audio rates are in ./langs (the page reads them without this file's parsers).

export { IN_RATE, isVoiceLang, OUT_RATE, VOICE_LANGS };
export type { VoiceLang };

/** "paused": something made a sound while the assistant spoke and the API is judging it (a cough or "hmm" = the reply goes on, real words = it ends); no sound is played meanwhile. */
export type VoiceState = "listening" | "thinking" | "speaking" | "paused";
export type Step = "working" | "looking";
export type LimitReason = "session" | "daily_limit" | "idle" | "goodbye";
/** A source the answer rests on (as Ask's): its words only; the browser draws them, it does not follow a link of the API's. */
export type VoiceSource = { kind: string; label: string };

/** `who` is "owner", "team" or the name the assistant would say. */
export type PracticeFollowUp = { why: "asked_to_be_called" | "question"; who: string };
export type PracticeReply = { answer: "yes" | "no" | "maybe" | "unclear"; note: string | null };
export type ServerMessage =
  | { type: "ready"; sessionId: string; language: VoiceLang; /** practice_call: the call\'s background sound to loop; absent or null = none */ background?: CallBackground | null; sessionSeconds: number | null; daySecondsLeft: number | null; /** The conversation the spoken turns belong to (the written chat's own thread); null from an older API. */ conversationId: string | null }
  | { type: "state"; state: VoiceState; step: Step | null }
  | { type: "caption"; who: "user" | "assistant"; text: string; final: boolean; spoken: boolean }
  /** What the person is saying, word by word (final: false), then once settled (final: true). */
  | { type: "transcript"; text: string; final: boolean }
  /** An ACTION is proposed: the plan waits for the owner's yes (a tap, or a spoken "yes" the API recognises). */
  | { type: "confirm_action"; action: ConfirmAction }
  /** practice_call: what a real call would do with what was just said (nothing is saved in practice): not being called, and/or a to-do for a person (C1's follow-up contract). At least one of the two. */
  | { type: "practice_outcome"; doNotCall?: "yes" | "unsure"; followUp?: PracticeFollowUp; /** an outgoing rehearsal (outgoing-employee.md): what the person answered */ reply?: PracticeReply }
  /** The Lead Finder's card (docs/contracts/lead-finder.md 1b): a search's plan waiting for the OK, or its result after a spoken "yes". Read with the same SearchOut reader as the typed chat's. */
  | { type: "lead_finder"; card: LeadFinderCard }
  /** The owner's answer to a plan went through (by tap or by voice). */
  | { type: "action"; actionId: string; status: "confirmed" | "declined" | "expired" }
  | { type: "audio_end"; turn: number }
  | { type: "audio_stop" }
  | { type: "interrupted"; ms: number; /** What the person actually heard before cutting in (null: the API did not say). */ spoken: string | null }
  | { type: "paused"; ms: number }
  | { type: "resumed"; after: string }
  | { type: "notice"; code: "session_ending"; secondsLeft: number }
  | ({ type: "source" } & VoiceSource)
  | { type: "draft" }
  | { type: "timings"; turn: number; tier: string; firstSoundMs: number | null }
  | { type: "language"; language: VoiceLang }
  /** The voice that speaks this turn (before its first sound): the screen says "speaking in Telugu · Ramya". */
  | { type: "voice"; voiceId: string; language: VoiceLang | null; name: string | null }
  | { type: "error"; code: string; message: string; fatal: boolean }
  | { type: "limit"; reason: LimitReason }
  | { type: "pong" };

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const text = (v: unknown, max: number): string | null => (typeof v === "string" && v.length <= max ? v : null);

/** One text frame of the API, or null for anything that is not one of its messages. */
export function parseServerMessage(raw: unknown): ServerMessage | null {
  if (typeof raw !== "string" || raw.length > 20_000) return null;
  let json: unknown;
  try {
    json = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRec(json) || typeof json.type !== "string") return null;
  switch (json.type) {
    case "ready": {
      const limits = isRec(json.limits) ? json.limits : {};
      return isVoiceLang(json.language) && typeof json.session_id === "string" ? { type: "ready", sessionId: json.session_id.slice(0, 80), language: json.language, ...(parseBackground(json.background) ? { background: parseBackground(json.background) } : {}), sessionSeconds: num(limits.session_seconds), daySecondsLeft: num(limits.day_seconds_left), conversationId: typeof json.conversation_id === "string" && UUID.test(json.conversation_id) ? json.conversation_id : null } : null;
    }
    case "state": {
      if (json.state !== "listening" && json.state !== "thinking" && json.state !== "speaking" && json.state !== "paused") return null;
      return { type: "state", state: json.state, step: json.step === "working" || json.step === "looking" ? json.step : null };
    }
    case "transcript": {
      const t = text(json.text, 4000);
      return t === null ? null : { type: "transcript", text: t, final: json.final === true };
    }
    case "confirm_action": {
      const action = parsePlan(json);
      return action === null ? null : { type: "confirm_action", action };
    }
    case "lead_finder": {
      const card = readChatCard(json);
      return card === null ? null : { type: "lead_finder", card };
    }
    case "action":
      return typeof json.action_id === "string" && UUID.test(json.action_id) && (json.status === "confirmed" || json.status === "declined" || json.status === "expired") ? { type: "action", actionId: json.action_id, status: json.status } : null;
    case "voice":
      return typeof json.voice_id === "string" && json.voice_id.length > 0 && json.voice_id.length <= 80 ? { type: "voice", voiceId: json.voice_id, language: isVoiceLang(json.language) ? json.language : null, name: text(json.name, 40) } : null;
    case "intent": // what the router decided is for the API's logs; "clarify" and "reply" need nothing more: the spoken words are in the captions
    case "reply":
    case "clarify":
      return { type: "pong" };
    case "caption": {
      const t = text(json.text, 12_000);
      if ((json.who !== "user" && json.who !== "assistant") || t === null) return null;
      return { type: "caption", who: json.who, text: t, final: json.final !== false, spoken: json.spoken !== false };
    }
    case "practice_outcome": {
      const doNotCall = json.do_not_call === "yes" || json.do_not_call === "unsure" ? json.do_not_call : null;
      const why = json.follow_up === "asked_to_be_called" ? ("asked_to_be_called" as const) : json.follow_up === "question" ? ("question" as const) : null;
      const who = typeof json.with === "string" && json.with.trim() !== "" && json.with.trim().length <= 40 ? json.with.trim() : null;
      const followUp = why && who ? { why, who } : null;
      const answer = json.reply === "yes" || json.reply === "no" || json.reply === "maybe" || json.reply === "unclear" ? json.reply : null;
      const reply: PracticeReply | null = answer ? { answer, note: typeof json.note === "string" && json.note.trim() !== "" ? json.note.trim().slice(0, 200) : null } : null;
      return doNotCall || followUp || reply ? { type: "practice_outcome", ...(doNotCall ? { doNotCall } : {}), ...(followUp ? { followUp } : {}), ...(reply ? { reply } : {}) } : null;
    }
    case "audio_end":
      return { type: "audio_end", turn: num(json.turn) ?? 0 };
    case "audio_stop":
      return { type: "audio_stop" };
    case "interrupted":
      return { type: "interrupted", ms: num(json.ms) ?? 0, spoken: text(json.spoken, 4000) };
    case "paused":
      return { type: "paused", ms: num(json.ms) ?? 0 };
    case "resumed":
      return { type: "resumed", after: typeof json.after === "string" ? json.after.slice(0, 20) : "" };
    case "notice": {
      const left = num(json.seconds_left);
      return json.code === "session_ending" && left !== null ? { type: "notice", code: "session_ending", secondsLeft: left } : null;
    }
    case "source": {
      const label = text(json.label, 300);
      return label === null ? null : { type: "source", kind: typeof json.kind === "string" ? json.kind.slice(0, 40) : "", label };
    }
    case "draft":
      return { type: "draft" };
    case "timings":
      return { type: "timings", turn: num(json.turn) ?? 0, tier: typeof json.tier === "string" ? json.tier.slice(0, 20) : "", firstSoundMs: num(json.first_sound_ms) };
    case "language":
      return isVoiceLang(json.language) ? { type: "language", language: json.language } : null;
    case "error": {
      const code = text(json.code, 60);
      const message = text(json.message, 400);
      return code === null || message === null ? null : { type: "error", code, message, fatal: json.fatal === true };
    }
    case "limit":
      return json.reason === "session" || json.reason === "daily_limit" || json.reason === "idle" || json.reason === "goodbye" ? { type: "limit", reason: json.reason } : null;
    case "pong":
      return { type: "pong" };
    default:
      return null;
  }
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const str = (v: unknown, max: number): string | null => (typeof v === "string" && v.length <= max ? v : null);
const whole = (v: unknown): number | null => (typeof v === "number" && Number.isInteger(v) && v >= 0 ? v : null);
/** The plan of a `confirm_action` message (the same fields as the typed reply's: lib/api/turns.ts, which is server-only), or null when anything is off: a plan that cannot be read is never shown. */
export function parsePlan(json: Record<string, unknown>): ConfirmAction | null {
  const id = json.action_id;
  const title = str(json.title, 300);
  const summary = str(json.summary, 2000);
  const status = json.status === undefined ? "proposed" : json.status;
  const channel = json.channel ?? null;
  if (typeof id !== "string" || !UUID.test(id) || title === null || summary === null || !Array.isArray(json.steps) || json.steps.length > 20) return null;
  if (!["proposed", "confirmed", "declined", "expired", "running", "done"].includes(status as string) || (channel !== null && !["call", "whatsapp", "both"].includes(channel as string))) return null;
  const steps = json.steps.map((x) => str(x, 400));
  if (steps.includes(null)) return null;
  const est = typeof json.estimate === "object" && json.estimate !== null ? (json.estimate as Record<string, unknown>) : null;
  const estimate = est && whole(est.messages) !== null && whole(est.call_minutes) !== null && whole(est.cost_paise) !== null ? { messages: whole(est.messages) as number, callMinutes: whole(est.call_minutes) as number, costPaise: whole(est.cost_paise) as number } : null;
  return { actionId: id, title, summary, steps: steps as string[], count: whole(json.count), channel: channel as ConfirmAction["channel"], estimate, needsSecondFactor: json.needs_second_factor === true, expiresAt: str(json.expires_at, 60) ?? "", status: status as ConfirmAction["status"], language: languageTag(json.language), when: parseWhen(json.when), extras: parsePlanExtras(json) };
}

/** The closed words for an end of the session (the keys are `bv.end.*`): from a `limit` message, a fatal `error` or the close code. */
export type EndWord = "session" | "daily" | "idle" | "busy" | "rate" | "signin" | "refused" | "gone" | "unavailable" | "left" | "goodbye";
export function endWordOf(close: { code: number; reason?: string } | null, last: { limit?: LimitReason; errorCode?: string } = {}): EndWord {
  if (last.limit === "session") return "session";
  if (last.limit === "daily_limit") return "daily";
  if (last.limit === "idle") return "idle";
  if (last.limit === "goodbye") return "goodbye"; // the person said bye: nothing to explain
  if (last.errorCode === "busy") return "busy";
  if (last.errorCode === "rate_limited") return "rate";
  if (last.errorCode === "daily_limit") return "daily";
  const code = close?.code ?? 1000;
  if (code === 4401) return "signin";
  if (code === 4403) return "refused";
  if (code === 4404) return "gone";
  if (code === 4429) return "busy";
  if (code === 4503) return "unavailable";
  return code === 1000 ? "left" : "unavailable";
}

/** The messages to the API. `sttLanguage` pins the recogniser to one language (partials come in that script from the first word; absent = the API listens for any language). `mode` "dictate" = words only (no answer, no voice, nothing stored); `conversationId` = the written chat's thread, so typed, dictated and spoken turns are ONE conversation. */
/** "practice_call" (app v4, C1 #402): the Owner plays a customer and hears the phone assistant exactly as a caller would (the saved training, the inbound opening line); nothing is stored. */
export type VoiceMode = "live" | "dictate" | "practice_call";
export const startMessage = (accessToken: string, language: VoiceLang, extra: { mode?: VoiceMode; conversationId?: string | null; sttLanguage?: VoiceLang | null; /** practice_call: the AI employee who answers (absent or unknown = the main one, as on a real call); live: the employee whose page is open, whom the words change */ employeeId?: string | null; /** practice_call only: rehearse the call this employee would MAKE, to a person of this name (the employee speaks first). Only for an API that has it: an older one would ignore it and answer as on an incoming call. */ rehearse?: { personName: string | null } | null } = {}): string =>
  JSON.stringify({ type: "start", access_token: accessToken, language, ...(extra.mode !== "dictate" && extra.employeeId && UUID.test(extra.employeeId) ? { employee_id: extra.employeeId } : {}), ...(extra.mode === "practice_call" && extra.rehearse ? { rehearse: "outgoing", person_name: extra.rehearse.personName?.trim().slice(0, 80) || null } : {}), ...(extra.mode === "dictate" || extra.mode === "practice_call" ? { mode: extra.mode } : {}), ...(extra.sttLanguage ? { stt_language: extra.sttLanguage } : {}), ...(extra.conversationId && UUID.test(extra.conversationId) ? { conversation_id: extra.conversationId } : {}) });
export const BARGE_IN = JSON.stringify({ type: "barge_in" });
/** "Something made a sound while it spoke": the API pauses the reply and judges it (a cough, "hmm", "haan", "ok" = it resumes after a short quiet; real words = it ends the reply and those words are the next turn). An API that does not know it treats it as a plain barge_in. */
export const BARGE_IN_VERIFY = JSON.stringify({ type: "barge_in", verify: true });
/** The owner's tap on a plan card, sent on the same socket the assistant listens on (so it hears the decision and goes on talking). `change` = "no, let me change it": the API drops the plan, asks aloud what to change and listens (C1 #610). */
export const CHANGE_DECISION: "no" | "change" = "change";
export const confirmMessage = (actionId: string, decision: "yes" | "no" | "change", secondConfirm = false): string => JSON.stringify({ type: "confirm", action_id: actionId, decision, ...(secondConfirm && decision === "yes" ? { second_confirm: true } : {}) });
export const STOP = JSON.stringify({ type: "stop" });
export const PING = JSON.stringify({ type: "ping" });
/** `"auto"` un-pins: the recogniser detects again and the session follows the caller's language from the next turn; a language pins it. */
export const setLanguageMessage = (language: VoiceLang | "auto"): string => JSON.stringify({ type: "set_language", language });

/** The address of the socket for a workspace, from the API's https address (never from anything the browser holds). null when the address is not a plain http(s) one. */
export function voiceSocketUrl(apiBase: string, tenantId: string): string | null {
  try {
    const u = new URL(apiBase);
    if (u.protocol !== "https:" && u.protocol !== "http:") return null;
    return `${u.protocol === "https:" ? "wss:" : "ws:"}//${u.host}/v1/tenants/${encodeURIComponent(tenantId)}/voice-chat`;
  } catch {
    return null;
  }
}
