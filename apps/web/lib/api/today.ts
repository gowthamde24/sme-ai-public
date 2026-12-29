import { REPLY_KINDS, isReplyKind, type ReplyKind } from "@/lib/billing/reply-kinds";
import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseCallBack, type CallBackField } from "@/lib/calls/call-back";
import { hungUpCallBack } from "@/lib/screens/flag";

/**
 * Today and the helpers' status (job AD / D3), read from `GET /v1/tenants/{tenant}/today` and `.../agents/status` (the AI usage is lib/api/ai-usage.ts). Server side only,
 * with the signed-in user's own token. The field names are the contract's, exactly (snake_case, as the API sends them). Money is integer paise.
 * A response that does not match the contract is an error and nothing is shown: never a guess, never a half-filled screen.
 *
 * What a person is shown depends on their role, decided by the database: a Viewer gets zeros and empty lists, Sales get the cards and the recent steps but nothing
 * to approve, an Admin gets approvals, and only the Owner is asked about money held on closed orders. A screen should show what it is given.
 */
export type NeedsYouKind = ReplyKind | "quote_approval" | "followup_due" | "order_money_held" | "outbox_approval" | "call_approval" | "hot_lead_waiting" | "outreach_paused" | "material_quote_approval" | "campaign_approval" | "fees_overdue" | "person_requested" | "follow_up_owed" | "hung_up" | "visit_requested" | "voice_credits" | "credits_low" | "line_renewal" | "enquired_again" | "crm_push_failing" | "indiamart_key_expired" | "two_step_off" | "phone_needs_prices" | "support_asks" | "whatsapp_payment_needed" | "visit_change_requested" | "refusal_to_check" | "auto_replies_paused" | "unknown_item";
export type NeedsYouAgent = "quote_writer" | "followup_desk" | "order_desk";

/**
 * Where "Open" goes: a quote, a lead (its follow-ups), an enquiry or an order. Today's items carry a quote, a lead or an order; a quote's own row (`fetchQuotes`) carries its `enquiry_id`.
 * `outbox_message` and `call_request` (job AT) are the ids of a WhatsApp message held for approval and of a request to phone a customer: they have no page of their own, Today decides them in place.
 * `outreach_batch` (Lead Desk) is a calling plan: a hot lead's hand-off names the lead, a plan paused by a limit names the batch.
 * `phone_call` (C1 #347, 5 Nov): a call in which the caller asked to talk to a person; Today decides it in place (Call back, Done).
 */
// 20 Nov (C1 #6xx): `calls` (outreach_paused: calls paused because 2+ people asked to stop; the id is the workspace's own: opens the Do-Not-Call list) and `message` (message_needs_change: a template WhatsApp sent back: opens Chats > Templates). An item whose target type is a word this screen does not know is a generic row, never an error.
export const TARGET_TYPES = ["quote", "lead", "enquiry", "order", "outbox_message", "call_request", "outreach_batch", "material_quote", "campaign", "fees", "phone_call", "billing", "calls", "message", "price_list", "connectors", "lead_sources", "security", "support_access", "whatsapp"] as const;
export type TargetType = (typeof TARGET_TYPES)[number];
export interface Target {
  type: TargetType;
  id: string;
}

export interface NeedsYouItem {
  kind: NeedsYouKind;
  id: string;
  customer: string;
  city: string | null;
  agent: NeedsYouAgent;
  summary: string;
  /** ISO 8601 */
  at: string;
  amount_paise: number | null;
  target: Target;
  /** C1's `call_back` (1 Dec 2026), on person_requested, visit_requested and follow_up_owed only: the number of a caller who asked to be called back. Absent = the API did not send the field; null = no number kept. Never logged. */
  callBack?: CallBackField;
  /** What the API's sentence was made from (C1 #1273): a number, a closed word, a time or a template name, by kind. The sentence is worded again from it in the person's language; absent = an API from before. */
  ref?: string;
  /** C1 #1709 (app audit 22 Dec, item 25): the item came from a TEST call (still listed; the card says "From a test call" so nobody rings a tester). Only `true` is kept; missing (an older API) or any other value = not marked. */
  fromTestCall?: true;
  /** Only on `unknown_item`: the API sent no target this screen can read, so the row has nothing to open (its `target` is a placeholder, never followed). */
  noTarget?: boolean;
}

export interface RecentStep {
  kind: "order_step";
  order_ref: string;
  customer: string;
  text: string;
  /** ISO 8601 */
  at: string;
  target: Target;
}

export interface Today {
  cards: { waiting: number; money_held_paise: number; orders_open: number };
  needs_you: NeedsYouItem[];
  /** at most 5, newest first */
  recent: RecentStep[];
  /** Items of a kind this screen draws elsewhere or not yet (a top-up notice has its own card), left out of `needs_you`. The API's `waiting` counts them, so a count shown to the person subtracts them. */
  skipped?: number;
  /** C1's `sent_on_request` (2 Dec 2026): "3 sent on request today", a server sentence; null = nothing went today, a Viewer, or the feature is off. Absent = an API from before it. */
  sentOnRequest?: { count: number; sentence: string } | null;
}

export const AGENT_KEYS = ["main", "lead_finder", "researcher", "requirement_analyst", "quote_writer", "followup_desk", "order_desk"] as const;
export type AgentKey = (typeof AGENT_KEYS)[number];

export interface AgentStatus {
  agent: AgentKey;
  /** `switched_off`: the helper exists and a switch (the platform's, its own, or the workspace's) is off. `not_available`: it does not exist yet. */
  state: "idle" | "working" | "not_available" | "switched_off";
  job: string;
  /** `target` is always on the wire (null when the event has no screen); optional here so screens written before it existed still compile. */
  last_event: { text: string; at: string; target?: Target | null } | null;
  /** WHY a helper is off (C1's agents-switches.md, 14 Dec 2026): null when it is on, has no switch, or the API does not say yet */
  why_off?: WhyOff;
}
/** `platform_off` the system's own switch; `not_open_for_workspace` the helper is not open for this workspace yet (turning the workspace switch on does not open it); `workspace_off` the workspace's own switch (first run); `helper_off` the Owner switched this helper off. */
export const WHY_OFF = ["platform_off", "not_open_for_workspace", "workspace_off", "helper_off"] as const;
export type WhyOff = (typeof WHY_OFF)[number] | null;
export const whyOffOf = (v: unknown): WhyOff => ((WHY_OFF as readonly unknown[]).includes(v) ? (v as WhyOff) : null);

type Rec = Record<string, unknown>;
const isRecord = (v: unknown): v is Rec => typeof v === "object" && v !== null && !Array.isArray(v);
function bad(what: string): never {
  throw new ApiContractError(`Unexpected ${what} in a Today response.`);
}

const MAX_PAISE = 1_000_000_000_000;
function paise(v: unknown, what: string): number {
  return typeof v === "number" && Number.isSafeInteger(v) && v >= 0 && v <= MAX_PAISE ? v : bad(what);
}
function count(v: unknown, what: string): number {
  return typeof v === "number" && Number.isSafeInteger(v) && v >= 0 && v <= 1_000_000 ? v : bad(what);
}
function text(v: unknown, what: string, max = 600): string {
  return typeof v === "string" && v.trim() !== "" && v.length <= max ? v : bad(what);
}
function when(v: unknown, what: string): string {
  return typeof v === "string" && /^\d{4}-\d{2}-\d{2}T/.test(v) && !Number.isNaN(Date.parse(v)) ? v : bad(what);
}

// 5 Nov (C1 #347): person_requested, a caller asked for a person (the team calls back, then marks it done: POST /calls/{id}/handled)
// 1 Dec (C1, follow-up.md): follow_up_owed, a call said somebody would follow up (called back, or an answer): the same envelope as person_requested; cleared by the call's "handled"
// 25 Dec: hung_up, a caller nobody could help (they hung up, or we could not take the call): one item per number, `ref` = "<hung_up|not_through>|<seconds>|<calls>"; only with HUNG_UP_CALL_BACK
// 5 Nov (C1 #354): visit_requested, a caller agreed a visit time on the call (the team books it in Visits, then marks it done the same way)
// 4 Nov (C1 #307): a draft building-materials quote, a draft campaign (a fee reminder ...), a school's overdue fees (one row: a count and a total, no child's name)
// 6 Nov (C1, after #376): voice_credits, Cartesia voice at 80 or 100 percent of today's limit or this month's credits (the summary is the API's; target {type: "billing", id: the workspace}); the platform owner's workspace, Owner and Admin only
// 17 Nov (C1 #799): enquired_again, a known customer enquired again through a live source (a new arrival on their lead, the standing rule ran): "reply or call back", target the lead; once per customer, gone when the lead is no longer New or a message went out
const KINDS: readonly NeedsYouKind[] = [...REPLY_KINDS, "quote_approval", "followup_due", "order_money_held", "outbox_approval", "call_approval", "hot_lead_waiting", "outreach_paused", "material_quote_approval", "campaign_approval", "fees_overdue", "person_requested", "follow_up_owed", "hung_up", "visit_requested", "voice_credits", "credits_low", "line_renewal", "enquired_again", "crm_push_failing", "indiamart_key_expired", "two_step_off", "support_asks", "whatsapp_payment_needed", "visit_change_requested", "refusal_to_check", "auto_replies_paused", "phone_needs_prices"];
const AGENTS: readonly NeedsYouAgent[] = ["quote_writer", "followup_desk", "order_desk"];

export function parseTarget(json: unknown): Target {
  if (!isRecord(json) || !TARGET_TYPES.includes(json.type as TargetType)) return bad("target");
  if (typeof json.id !== "string" || !isCanonicalUuid(json.id)) return bad("target id");
  return { type: json.type as TargetType, id: json.id };
}

export function parseNeedsYouItem(json: unknown): NeedsYouItem {
  if (!isRecord(json)) return bad("item");
  const { kind, id, customer, city, agent, summary, at, amount_paise: amount } = json;
  if (!KINDS.includes(kind as NeedsYouKind)) return bad("kind");
  if (typeof id !== "string" || !isCanonicalUuid(id)) return bad("id");
  if (!AGENTS.includes(agent as NeedsYouAgent)) return bad("agent");
  if (city !== null && (typeof city !== "string" || city.length > 200)) return bad("city");
  return {
    kind: kind as NeedsYouKind,
    id,
    // a message or a call about a lead with no company on record has no customer name: the API sends null and the card says "a customer"
    // the voice limit's row is about the shop's ₹ balance, never a "customer" called "Voice credits" (owner, 14 Nov: the row reads "₹ balance is low · Top up", never "Voice credits")
    customer: isReplyKind(kind) || kind === "voice_credits" || kind === "credits_low" || kind === "line_renewal" ? "Your balance" : customer === null && (kind === "outbox_approval" || kind === "call_approval" || kind === "hot_lead_waiting") ? "" : text(customer, "customer", 200),
    city: city as string | null,
    agent: agent as NeedsYouAgent,
    // the API's sentence about the voice limit names our supplier and our costs; a customer is only told what matters to them (owner, 13 Nov 2026: "₹ balance is low · Top up")
    summary: kind === "voice_credits" ? "₹ balance is low · Top up" : kind === "credits_low" ? "Your balance is low · Add credits" : text(summary, "summary"),
    at: when(at, "at"),
    amount_paise: amount === null ? null : paise(amount, "amount_paise"),
    target: parseTarget(json.target),
    ...(typeof json.ref === "string" && json.ref.length <= 300 ? { ref: json.ref } : {}),
    ...((kind === "person_requested" || kind === "visit_requested" || kind === "follow_up_owed" || kind === "hung_up") && "call_back" in json ? { callBack: parseCallBack(json.call_back) } : {}),
    ...(json.from_test_call === true ? { fromTestCall: true as const } : {}),
  };
}

export function parseRecentStep(json: unknown): RecentStep {
  if (!isRecord(json)) return bad("step");
  if (json.kind !== "order_step") return bad("step kind");
  return {
    kind: "order_step",
    order_ref: text(json.order_ref, "order_ref", 60),
    customer: text(json.customer, "customer", 200),
    text: text(json.text, "text"),
    at: when(json.at, "at"),
    target: parseTarget(json.target),
  };
}

/**
 * An item whose `kind` is a word this screen does not know (a newer API, for example `outbox_approval` or `call_approval` from the send policy) is SKIPPED, not an error: Today shows the
 * kinds it can draw and keeps working while a new kind is built on its own screen. Only a string kind counts as "unknown": a missing or non-text kind, or a known kind with a bad field, is
 * still a contract error (the screen never shows a guess). `parseNeedsYouItem` itself stays strict.
 */
function isUnknownKind(item: unknown): boolean {
  if (!isRecord(item) || typeof item.kind !== "string") return false;
  if (!KINDS.includes(item.kind as NeedsYouKind)) return true;
  // a LINK-ONLY kind whose target is of a TYPE this screen does not know (a newer API): the same generic row, never a failed Today (the whole read must not break for one row's address).
  // The kinds decided IN PLACE on Today with their target's id (a held message, a call request, a person's or a visit request, an enquiry again) stay strict: a wrong target there is a contract error.
  return LINK_ONLY.includes(item.kind as NeedsYouKind) && isRecord(item.target) && typeof item.target.type === "string" && !TARGET_TYPES.includes(item.target.type as TargetType);
}
const LINK_ONLY: readonly NeedsYouKind[] = [...REPLY_KINDS, "quote_approval", "followup_due", "order_money_held", "hot_lead_waiting", "outreach_paused", "material_quote_approval", "campaign_approval", "fees_overdue", "voice_credits", "credits_low", "line_renewal", "crm_push_failing", "indiamart_key_expired", "two_step_off", "support_asks", "whatsapp_payment_needed", "auto_replies_paused", "phone_needs_prices"];

/**
 * An item of a kind this screen does not know is shown as a generic row ("Needs a look", the customer, Open), never dropped silently and never a broken page (owner, 17 Nov: the owner must never miss an item). It is logged so somebody builds
 * the card. What the row needs is the least there is: a usable id; the customer's name is optional ("" says "a customer") and so is the target (without a readable one the row has no Open). Only an item with no usable id is left out (it
 * cannot be told from another), logged and counted. The kind is NOT kept (it is `unknown_item`): the card never guesses what an unknown kind means, and an API's amount or city is not shown for it.
 */
export function parseUnknownItem(item: unknown): NeedsYouItem | null {
  if (!isRecord(item) || typeof item.kind !== "string") return null;
  console.warn(`Today: an item of the unknown kind "${String(item.kind).slice(0, 60)}" is shown as a generic row`);
  try {
    const id = typeof item.id === "string" && isCanonicalUuid(item.id) ? item.id : bad("id");
    let target: Target | null = null;
    try {
      target = parseTarget(item.target);
    } catch {
      console.warn(`Today: the unknown item "${String(item.kind).slice(0, 60)}" has no target this screen can read: its row has no Open`);
    }
    return {
      kind: "unknown_item",
      id,
      customer: typeof item.customer === "string" && item.customer.length <= 200 ? item.customer : "",
      city: null,
      agent: AGENTS.includes(item.agent as NeedsYouAgent) ? (item.agent as NeedsYouAgent) : "followup_desk",
      summary: typeof item.summary === "string" && item.summary.length <= 600 ? item.summary : "",
      at: when(item.at, "at"),
      amount_paise: null,
      target: target ?? { type: "billing", id },
      ...(target === null ? { noTarget: true } : {}),
    };
  } catch {
    console.warn("Today: an item of an unknown kind has no usable id and is left out");
    return null;
  }
}

/** The one line about what was sent on request today: a count and the server's own sentence (short plain text); anything else is no line. */
export function parseSentOnRequest(v: unknown): { count: number; sentence: string } | null {
  if (!isRecord(v)) return null;
  const { count, sentence } = v;
  return typeof count === "number" && Number.isSafeInteger(count) && count > 0 && count <= 100_000 && typeof sentence === "string" && sentence.trim() !== "" && sentence.length <= 120 ? { count, sentence: sentence.trim() } : null;
}

export function parseToday(json: unknown): Today {
  if (!isRecord(json) || !isRecord(json.cards) || !Array.isArray(json.needs_you) || !Array.isArray(json.recent)) return bad("body");
  if (json.recent.length > 5) return bad("recent steps (more than five)");
  const shown: NeedsYouItem[] = [];
  let skipped = 0;
  for (const item of json.needs_you) {
    if (isRecord(item) && item.kind === "hung_up" && !hungUpCallBack()) {
      skipped += 1; // HUNG_UP_CALL_BACK is off on the web: the item is not shown and not counted
      continue;
    }
    if (!isUnknownKind(item)) shown.push(parseNeedsYouItem(item));
    else {
      const generic = parseUnknownItem(item);
      if (generic) shown.push(generic);
      else skipped += 1;
    }
  }
  return {
    cards: {
      waiting: count(json.cards.waiting, "waiting"),
      money_held_paise: paise(json.cards.money_held_paise, "money_held_paise"),
      orders_open: count(json.cards.orders_open, "orders_open"),
    },
    needs_you: shown,
    recent: json.recent.map(parseRecentStep),
    ...("sent_on_request" in json ? { sentOnRequest: parseSentOnRequest(json.sent_on_request) } : {}),
    skipped,
  };
}

export function parseAgentsStatus(json: unknown): AgentStatus[] {
  if (!Array.isArray(json) || json.length !== AGENT_KEYS.length) return bad("helpers list (it is always all seven)");
  return json.map((row, i) => {
    if (!isRecord(row)) return bad("helper");
    if (row.agent !== AGENT_KEYS[i]) return bad("helper order");
    if (row.state !== "idle" && row.state !== "working" && row.state !== "not_available" && row.state !== "switched_off") return bad("helper state");
    let last: AgentStatus["last_event"] = null;
    if (row.last_event !== null) {
      if (!isRecord(row.last_event)) return bad("last_event");
      last = {
        text: text(row.last_event.text, "last_event text"),
        at: when(row.last_event.at, "last_event at"),
        target: row.last_event.target === null || row.last_event.target === undefined ? null : parseTarget(row.last_event.target),
      };
    }
    return { agent: AGENT_KEYS[i], state: row.state, job: text(row.job, "job"), last_event: last, why_off: whyOffOf(row.why_off) };
  });
}

const tenantPath = (tenantId: string, tail: string) => `/v1/tenants/${encodeURIComponent(tenantId)}/${tail}`;

/** `GET /v1/tenants/{tenant}/today`: what waits for the caller, the money held, the open orders, the last five order steps. Any member. */
export async function getToday(accessToken: string, tenantId: string): Promise<Today> {
  return parseToday(await apiRequest(tenantPath(tenantId, "today"), accessToken));
}

/** `GET /v1/tenants/{tenant}/agents/status`: the seven helpers, always all seven in this order. Any member. */
export async function getAgentsStatus(accessToken: string, tenantId: string): Promise<AgentStatus[]> {
  return parseAgentsStatus(await apiRequest(tenantPath(tenantId, "agents/status"), accessToken));
}

/**
 * "Not now" on the two-step sign-in heads-up (C1 #1357, migration 997951): `POST /v1/tenants/{t}/today/heads-up/two_step_off/dismiss` (Owner; no body) answers `{kind, until}` and hides the item for this person for 30 days (it may
 * come back after that). Safe to repeat. Only a 200 counts.
 */
export async function dismissTwoStepHeadsUp(token: string, tenantId: string): Promise<void> {
  if (!isCanonicalUuid(tenantId)) bad("tenant id");
  await apiRequest(`/v1/tenants/${tenantId}/today/heads-up/two_step_off/dismiss`, token, { method: "POST" });
}
