import type { ConfirmAction } from "@/lib/api/turns";
import type { LeadFinderCard } from "@/lib/lead-finder/types";
import type { TaskError, TaskOut } from "@/lib/tasks/types";

/**
 * What the "Ask your team" box needs from the Agent OWL, as the box reads it. The answer of the real Agent OWL (Job AG, `POST /v1/tenants/{id}/assistant/messages`, server-sent events
 * of `text`, `source`, `draft`, `error` and `done`) is read by this app's own route (`app/app/tenants/[tenantId]/ask/route.ts`, with the signed-in person's token, which the browser never
 * holds) and passed on in THIS shape: each `target` ({type, id}) is already a path inside the workspace, or null when there is no screen. `transport.ts` reads that stream.
 * Everything an event carries is untrusted text (it can quote a customer's e-mail): the box draws it as plain text, never as markup, and follows a link only when it points inside this workspace.
 */
export type AskEvent =
  /** Progress, sent at once so the answer's stream opens before the answer is ready (job DG). The box shows its own waiting line and ignores it; it is never part of the answer. */
  | { type: "step" }
  /** The next piece of the answer, in the order it was written. */
  | { type: "text"; delta: string }
  /** Where a fact in the answer came from. `href` is a path inside this workspace, or null when the record has no screen of its own (a company, a price item). */
  | { type: "source"; label: string; href: string | null }
  /**
   * A draft the Agent OWL prepared. It is only a draft: a person approves it on the screen `href` names, or, when `href` is null (a customer reply has no approving screen yet), nowhere.
   * A customer reply carries the text in the customer's language (`summary`, `language`) and its English meaning (`gloss`); `machine` is true when a machine wrote the words.
   */
  | { type: "draft"; id: string; kind: string; title: string; summary: string; href: string | null; language?: string | null; gloss?: string | null; machine?: boolean }
  /** The answer could not be completed. Nothing was changed. `code` is one of a short closed list (see ERROR_CODES); anything else is the general sentence ("Sorry, I couldn't answer that — try again.", with "Try again"). */
  | { type: "error"; code?: string }
  /** The conversation turn ended; `conversationId` is the conversation to go on in (the next message continues it); older replies carry none. */
  | { type: "done"; conversationId?: string | null }
  /** An ACTION is proposed (the router decided the message was one): the plan, and one tap to approve it. Nothing has run. */
  | { type: "confirm_action"; action: ConfirmAction }
  /** The Lead Finder's card (docs/contracts/lead-finder.md section 1b): the plan of a search for new businesses (nothing searched yet), or its result. Only where the Lead Finder is available (the API sends none elsewhere). */
  | { type: "lead_finder"; card: LeadFinderCard }
  /** A request with several steps (C1 #673, contract conversation.md "Chains"): sent before the first step runs; `remaining` are the steps still to do after it ("next" does the next one). */
  | { type: "chain"; remaining: string[] }
  /** Voice only (job BF): the words the recording was heard as. The box shows them as the person's own message. */
  | { type: "heard"; text: string }
  /** Voice only: the spoken answer (base64, after the written one). The written answer stands without it. */
  | { type: "audio"; contentType: string; data: string }
  /** Voice only: the spoken answer could not be made. The written answer stands. */
  | { type: "audio_error"; code?: string }
  /** "Do it" mode only (night 4, tasks): made in the browser by the session, never read from the wire. The instruction became this plan (a task), or `task_error` says why it did not. */
  | { type: "task"; task: TaskOut }
  | { type: "task_error"; error: TaskError }
  /** The assistant does the work (C1's contract, docs/contracts/assistant-tools.md): a card of the answer (a file's preview, a plan, a secure key box, a setup's steps, "can't do yet"), still the API's raw JSON: the session reads it with `parseWorkCard` (lib/assistant-work/types.ts). */
  | { type: "work_card"; card: unknown };

/** Why an answer was refused or failed, in the words the box has a fixed sentence for. */
export const ERROR_CODES = [
  "ai_paused_until", "ai_paused_payer", "run_limit_reached", "agents_disabled", "forbidden", "model_busy", "model_not_configured",
  // voice (job BF): the recording was too long or too short, nothing could be heard, voice is not on, the speech service failed; `network` is made in the browser when the request cannot be made
  "voice_too_long", "voice_too_short", "voice_no_speech", "voice_unavailable", "voice_failed", "network",
] as const;

export type AskRequest = { question: string; lang: string; signal: AbortSignal; /** The conversation to go on in; null starts a new one (the conversation panel). */ conversationId?: string | null; /** The chat's language pill: "auto" or the language to reply in whatever the words are; absent = as before (the API detects it). */ replyLanguage?: string | null; /** The files that go with the message (their upload ids; C1's contract, docs/contracts/assistant-tools.md). */ attachmentIds?: readonly string[] };
export type AskTransport = (request: AskRequest) => AsyncIterable<AskEvent>;
/**
 * Part of an answer made in the browser, never sent anywhere (the assistant does the work, mock mode: the contract's "can't do yet" card for a PDF, a photo or a Word file). `alone`: the whole
 * answer is these events (the transport is not asked at all); otherwise they come after the transport's answer, before its `done`.
 */
export type LocalAnswer = { events: readonly AskEvent[]; alone: boolean };

/** A recording to ask with (job BF). `speak`: also ask for the answer to be spoken. */
export type VoiceRequest = { audio: Blob; lang: string; speak: boolean; signal: AbortSignal };
export type VoiceTransport = (request: VoiceRequest) => AsyncIterable<AskEvent>;
/** What the API says about voice for this person: `available` = a mic may be shown; `speech` = it can also speak the answer. */
export type VoiceStatus = { available: boolean; speech: boolean };

export type AskSource = { label: string; href: string | null };
export type AskDraft = { id: string; kind: string; title: string; summary: string; href: string | null; language: string | null; gloss: string | null; machine: boolean };

/** `live`: the box can ask. The other two say why it cannot: the Agent OWL is not built (`not_available`) or its switch is off (`switched_off`). */
export type Availability = "live" | "not_available" | "switched_off";
