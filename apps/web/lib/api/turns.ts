import { ApiContractError, apiRequest, apiStreamRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import type { LeadFinderCard } from "@/lib/lead-finder/types";

import { isKnownSource, parseAssistantEvent, parseSource, readSse, type AssistantEvent, type AssistantLanguage } from "./assistant";
import { readChatCard } from "./lead-finder-card";

/**
 * One conversation for the typed box and the voice circle (contract-conversation.md, 28 Oct), under `/v1/tenants/{id}/assistant`, with the signed-in person's own token (server side only):
 *   POST /turns                            {message_id, conversation_id | null, text, language_hint}  -> server-sent events: intent, step, text, source, draft, confirm_action, clarify, lead_finder, done, error
 *   GET  /conversations?limit&before       the person's own conversations, newest first
 *   GET  /conversations/{id}               the messages (with `kind`, `action` and the Lead Finder's card `lead_finder`)
 *   POST /conversations/{id}/archive       hides it (nothing is deleted)
 *   POST /actions/{action_id}/confirm      {decision: "yes" | "no"}   (the Owner; with the second factor when the plan says so)
 * There is NO mode switch: the router decides whether a message is small talk, general help, business data or an action, and `done.kind` says what the typed reply is: an answer, a plan to confirm, or one short question.
 */
export const ACTION_STATUSES = ["proposed", "confirmed", "declined", "expired", "running", "done"] as const;
export type ActionStatus = (typeof ACTION_STATUSES)[number];
export const CHANNELS = ["call", "whatsapp", "both"] as const;

import { languageTag, parseWhen, type PlanWhen } from "./plan-when";
import { parsePlanExtras, type PlanExtras } from "./plan-extras";
export type { PlanWhen } from "./plan-when";

export type ConfirmAction = {
  actionId: string;
  title: string;
  summary: string;
  steps: string[];
  count: number | null;
  channel: (typeof CHANNELS)[number] | null;
  estimate: { messages: number; callMinutes: number; costPaise: number } | null;
  needsSecondFactor: boolean;
  expiresAt: string;
  status: ActionStatus;
  /** The conversation's language as the API tags it (en, te, hi, kn, ta, ml, mr); null when it does not say (an older API). The title, summary and steps are already in it: they are shown as sent. */
  language?: string | null;
  /** When the plan will happen, structured (India time, minutes since midnight): the card writes the time phrase itself in the conversation's language. null: not given. */
  when?: PlanWhen | null;
  /** Who it reaches (audience), who it skips (consent), the day's limit and whether a second confirmation is needed: C1's big-plan fields, absent = not shown. */
  extras?: PlanExtras;
};

export type TurnEvent =
  | AssistantEvent
  | { type: "intent"; kind: "smalltalk" | "general" | "business" | "action" }
  | { type: "confirm_action"; action: ConfirmAction }
  | { type: "clarify"; question: string; actionId: string | null }
  /** A several-step request (C1 #673): the steps still to do after the one that runs now. */
  | { type: "chain"; step: number; remaining: string[] }
  /** The Lead Finder's plan card (or, after a "yes" in the chat, its result card) under the reply's sentence (docs/contracts/lead-finder.md section 1b). */
  | { type: "lead_finder"; card: LeadFinderCard }
  /** The assistant does the work (C1's contract, docs/contracts/assistant-tools.md): a work card, as the API wrote it; the browser reads it strictly (parseWorkCard). */
  | { type: "work_card"; card: Record<string, unknown> };

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const bad = (what: string): never => {
  throw new ApiContractError(`Unexpected ${what} in a conversation turn.`);
};
const text = (v: unknown, what: string, max: number): string => (typeof v === "string" && v.length <= max ? v : bad(what));
const whole = (v: unknown, what: string): number => (typeof v === "number" && Number.isInteger(v) && v >= 0 && v < 1e9 ? v : bad(what));

export function parseConfirmAction(json: unknown): ConfirmAction {
  if (!isRec(json)) return bad("plan");
  const id = json.action_id;
  if (typeof id !== "string" || !isCanonicalUuid(id)) return bad("plan id");
  const est = json.estimate;
  const status = json.status === undefined ? "proposed" : json.status;
  if (!(ACTION_STATUSES as readonly unknown[]).includes(status)) return bad("plan status");
  const channel = json.channel ?? null;
  if (channel !== null && !(CHANNELS as readonly unknown[]).includes(channel)) return bad("plan channel");
  if (!Array.isArray(json.steps) || json.steps.length > 20) return bad("plan steps");
  return {
    actionId: id,
    title: text(json.title, "plan title", 300),
    summary: text(json.summary, "plan summary", 2000),
    steps: json.steps.map((x) => text(x, "plan step", 400)),
    count: json.count === null || json.count === undefined ? null : whole(json.count, "plan count"),
    channel: channel as ConfirmAction["channel"],
    estimate: isRec(est) ? { messages: whole(est.messages, "estimate"), callMinutes: whole(est.call_minutes, "estimate"), costPaise: whole(est.cost_paise, "estimate") } : null,
    needsSecondFactor: json.needs_second_factor === true,
    expiresAt: text(json.expires_at, "plan expiry", 60),
    status: status as ActionStatus,
    language: languageTag(json.language),
    when: parseWhen(json.when),
    extras: parsePlanExtras(json),
  };
}

/** One server-sent event of a turn. A source may carry its screen as `open` (this contract) or `target` (Ask's): both are read as the same. A source of a kind this screen does not know is left out. */
export function parseTurnEvent(name: string, data: unknown): TurnEvent | null {
  if (!isRec(data) || data.type !== name) return bad("event");
  switch (name) {
    case "intent":
      return data.kind === "smalltalk" || data.kind === "general" || data.kind === "business" || data.kind === "action" ? { type: "intent", kind: data.kind } : null;
    case "confirm_action":
      return { type: "confirm_action", action: parseConfirmAction(data) };
    case "clarify":
      return { type: "clarify", question: text(data.question, "question", 1000), actionId: typeof data.action_id === "string" && isCanonicalUuid(data.action_id) ? data.action_id : null };
    case "chain":
      return { type: "chain", step: typeof data.step === "number" && Number.isInteger(data.step) && data.step >= 0 && data.step < 100 ? data.step : 0, remaining: Array.isArray(data.remaining) ? data.remaining.slice(0, 10).filter((x): x is string => typeof x === "string" && x.trim() !== "").map((x) => x.trim().slice(0, 200)) : [] };
    case "work_card":
      // the assistant does the work (C1's contract, docs/contracts/assistant-tools.md): the card goes on as the API wrote it; the browser reads it strictly (lib/assistant-work/types.ts parseWorkCard)
      return isRec(data.card) ? { type: "work_card", card: data.card } : null;
    case "lead_finder": {
      // a card that is not the contract's shape is left out (never drawn); the reply's sentence still stands
      const card = readChatCard(data);
      return card === null ? null : { type: "lead_finder", card };
    }
    case "source": {
      const fixed = isRec(data) && data.target === undefined && data.open !== undefined ? { ...data, target: data.open } : data;
      return isKnownSource(fixed) ? { type: "source", ...parseSource(fixed) } : null;
    }
    default:
      return parseAssistantEvent(name, data);
  }
}

/** `language`: the chat's language pill: "auto" (the API detects it, as always) or the language the reply is written in, whatever the words are. */
export const REPLY_LANGUAGES = ["auto", "te", "en", "hi", "kn", "ta", "ml", "mr"] as const;
export type ReplyLanguage = (typeof REPLY_LANGUAGES)[number];
export type TurnInput = { messageId: string; conversationId: string | null; text: string; languageHint?: AssistantLanguage | null; language?: ReplyLanguage | null; /** C1's contract, docs/contracts/assistant-tools.md: the uploaded files that go with the message (`attachment_ids`, at most 5). */ attachmentIds?: readonly string[]; /** Said on the page of one AI employee (docs/contracts/employees.md): the API changes THAT one. */ employeeId?: string };
const LANGS = ["te", "en", "hi", "kn"];

export async function* sendTurn(token: string, tenantId: string, input: TurnInput): AsyncGenerator<TurnEvent> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(input.messageId) || (input.conversationId !== null && !isCanonicalUuid(input.conversationId)) || (input.employeeId !== undefined && !isCanonicalUuid(input.employeeId))) throw new ApiContractError("id");
  const t = input.text.trim();
  if (t.length < 1 || t.length > 4000) throw new ApiContractError("text");
  const response = await apiStreamRequest(`/v1/tenants/${tenantId}/assistant/turns`, token, { message_id: input.messageId, conversation_id: input.conversationId, text: t, language_hint: input.languageHint && LANGS.includes(input.languageHint) ? input.languageHint : null, ...(input.language ? { language: input.language } : {}), ...(input.employeeId ? { employee_id: input.employeeId } : {}), ...(input.attachmentIds && input.attachmentIds.length > 0 ? { attachment_ids: input.attachmentIds.filter(isCanonicalUuid).slice(0, 5) } : {}) });
  for await (const { name, data } of readSse(response.body as ReadableStream<Uint8Array>)) {
    const event = parseTurnEvent(name, data);
    if (event !== null) yield event;
  }
}

export type ConversationItem = { id: string; title: string; updatedAt: string; messageCount: number; lastText: string };
export type HistoryMessage = { id: string; role: "user" | "assistant"; text: string; kind: string | null; action: { actionId: string; status: ActionStatus } | null; sources: { label: string }[]; /** The work cards this reply carried, as the API stored them (C1 14 Nov: file previews, plans, the message card, choose, ...); the browser reads each strictly (parseWorkCard). */ workCards: Record<string, unknown>[]; /** The Lead Finder's card this reply showed, with the search's state NOW (one per search, on the reply that showed the plan); null otherwise or when it cannot be read. */ leadFinder: LeadFinderCard | null; createdAt: string };

const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/assistant`;
};

export async function listConversations(token: string, tenantId: string, before?: string): Promise<{ items: ConversationItem[]; nextBefore: string | null }> {
  const q = new URLSearchParams({ limit: "30", ...(before && !Number.isNaN(Date.parse(before)) ? { before } : {}) });
  const json = await apiRequest(`${base(tenantId)}/conversations?${q.toString()}`, token);
  if (!isRec(json) || !Array.isArray(json.items)) return bad("conversation list");
  return {
    items: json.items.slice(0, 30).map((x) => {
      if (!isRec(x) || typeof x.id !== "string" || !isCanonicalUuid(x.id)) return bad("conversation");
      return { id: x.id, title: text(x.title ?? "", "title", 200), updatedAt: text(x.updated_at, "date", 60), messageCount: whole(x.message_count ?? 0, "count"), lastText: text(x.last_text ?? "", "last text", 400) };
    }),
    nextBefore: typeof json.next_before === "string" ? json.next_before : null,
  };
}

export async function getHistory(token: string, tenantId: string, conversationId: string): Promise<HistoryMessage[]> {
  if (!isCanonicalUuid(conversationId)) throw new ApiContractError("id");
  const json = await apiRequest(`${base(tenantId)}/conversations/${conversationId}`, token);
  if (!isRec(json) || !Array.isArray(json.messages)) return bad("conversation");
  return json.messages.slice(0, 400).map((m) => {
    if (!isRec(m) || typeof m.id !== "string" || (m.role !== "user" && m.role !== "assistant")) return bad("message");
    const a = isRec(m.action) && typeof m.action.action_id === "string" && isCanonicalUuid(m.action.action_id) && (ACTION_STATUSES as readonly unknown[]).includes(m.action.status) ? { actionId: m.action.action_id, status: m.action.status as ActionStatus } : null;
    return {
      id: m.id,
      role: m.role,
      text: text(m.text, "text", 12_000),
      kind: typeof m.kind === "string" ? m.kind.slice(0, 30) : null,
      action: a,
      sources: Array.isArray(m.sources) ? m.sources.filter(isKnownSource).slice(0, 8).map((s) => ({ label: parseSource(s).label })) : [],
      workCards: m.role === "assistant" && Array.isArray(m.work_cards) ? m.work_cards.filter((c): c is Record<string, unknown> => isRec(c) && typeof c.kind === "string").slice(0, 6) : [],
      leadFinder: m.role === "assistant" && m.lead_finder !== null && m.lead_finder !== undefined ? readChatCard(m.lead_finder) : null,
      createdAt: text(m.created_at ?? "", "date", 60),
    };
  });
}

export async function archiveConversation(token: string, tenantId: string, conversationId: string): Promise<void> {
  if (!isCanonicalUuid(conversationId)) throw new ApiContractError("id");
  await apiRequest(`${base(tenantId)}/conversations/${conversationId}/archive`, token, { method: "POST", body: JSON.stringify({}) });
}

export type ConfirmResult = { status: "confirmed" | "declined" };
/** Throws ApiRequestError: 403 `mfa_required` (ask for the code, retry), 409 `action_expired`, 409 `action_state`, 404. */
export async function confirmAction(token: string, tenantId: string, actionId: string, decision: "yes" | "no", secondConfirm = false): Promise<ConfirmResult> {
  if (!isCanonicalUuid(actionId)) throw new ApiContractError("id");
  const json = await apiRequest(`${base(tenantId)}/actions/${actionId}/confirm`, token, { method: "POST", body: JSON.stringify({ decision, ...(secondConfirm && decision === "yes" ? { second_confirm: true } : {}) }) });
  const status = isRec(json) ? json.status : null;
  return status === "confirmed" || status === "declined" ? { status } : bad("confirmation");
}
