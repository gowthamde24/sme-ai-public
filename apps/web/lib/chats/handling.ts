import type { Conversation, ThreadItem } from "@/lib/api/whatsapp";

/**
 * Who is handling a chat (design system v6, owner 13 Nov 2026): the chat list says, on each row, "Reply ready for you", "Answered by assistant", "Needs you" or how it ended. C1 is adding `handled_by`, `assistant_enabled` and `reply_ready` to `GET /conversations`;
 * until the API sends them the web works it out from what the list already has plus the outbox's waiting replies. This is the one place that mapping lives, so the rows, the filters and their counts always agree. Pure.
 *
 * THE MAPPING (the API's word always wins; the rest only when it is absent), first that applies:
 *   a reply of the assistant waits for the owner's OK (an outbox message with status needs_approval for this chat, or `reply_ready`)  -> reply_ready
 *   the customer asked us to stop                                              -> done
 *   `handled_by` needs_you                                                     -> needs_you
 *   `handled_by` done or owner                                                 -> done      (a person finished it)
 *   (`handled_by` assistant is NOT read as "answered by the assistant": C1, 23 Dec, it only means no person is needed right now; the rows below decide)
 *   an `outcome` word (visit_booked ...)                                       -> done      (said with that outcome)
 *   the assistant is switched off for this chat and the customer wrote last    -> needs_you
 *   the customer wrote last                                                    -> needs_you (nobody has answered yet)
 *   we wrote last and C1's `last_by` says the assistant wrote it                 -> assistant
 *   we wrote last, by a person, the shop phone, a reminder or nobody says who    -> answered  (planner, 23 Dec: never "by assistant" on a guess)
 */
export const HANDLING = ["reply_ready", "needs_you", "assistant", "answered", "done"] as const;
export type Handling = (typeof HANDLING)[number];
export const CHAT_FILTERS = ["all", "needs_you", "assistant", "done"] as const;
export type ChatFilter = (typeof CHAT_FILTERS)[number];

export const parseChatFilter = (v: string | string[] | undefined): ChatFilter => {
  const x = Array.isArray(v) ? v[0] : v;
  return (CHAT_FILTERS as readonly string[]).includes(x ?? "") ? (x as ChatFilter) : "all";
};

export type Row = Handling | null;
export function chatHandling(c: Pick<Conversation, "last_direction" | "stopped" | "handledBy" | "assistantEnabled" | "replyReady" | "outcome" | "lastBy">, replyWaiting: boolean): { state: Handling; outcome: string | null } {
  if (replyWaiting || c.replyReady) return { state: "reply_ready", outcome: null };
  if (c.stopped) return { state: "done", outcome: null };
  if (c.handledBy === "needs_you") return { state: "needs_you", outcome: null };
  if (c.handledBy === "owner" || c.handledBy === "done") return { state: "done", outcome: c.outcome ?? null };
  if (c.outcome) return { state: "done", outcome: c.outcome };
  if (c.last_direction === "in") return { state: "needs_you", outcome: null };
  return { state: c.lastBy === "assistant" ? "assistant" : "answered", outcome: null };
}

/** Which filter a state belongs to: "Needs you" holds both the waiting replies and the chats nobody has answered. */
export const inFilter = (state: Handling, filter: ChatFilter): boolean => filter === "all" || (filter === "needs_you" ? state === "reply_ready" || state === "needs_you" : state === filter);

export function filterCounts(states: readonly Handling[]): Record<ChatFilter, number> {
  return { all: states.length, needs_you: states.filter((s) => inFilter(s, "needs_you")).length, assistant: states.filter((s) => s === "assistant").length, done: states.filter((s) => s === "done").length };
}

/** Who made a bubble: only the API's `by` (C1, 23 Dec). When it says nothing, nobody is named: a person's own words were shown as the assistant's (planner, 23 Dec). */
export const sentByAssistant = (m: Pick<ThreadItem, "direction" | "by">): boolean => m.direction === "out" && m.by === "assistant";

/** The sender line of an outgoing bubble, as a word key: "sent by assistant", "sent by you", "sent from {brand}" (another member), "sent from the shop phone", "automatic message"; null = no line. `sent` false = it did not go (yet): "written by". */
export function senderKey(m: Pick<ThreadItem, "direction" | "by" | "byYou">, sent: boolean): string | null {
  if (m.direction !== "out") return null;
  switch (m.by) {
    case "assistant":
      return sent ? "chats6.by_assistant" : "chats6.written_by_assistant";
    case "owner":
      return m.byYou ? (sent ? "chats6.by_you" : "chats6.written_by_you") : sent ? "chats6.by_team" : "chats6.written_by_team";
    case "phone":
      return "chats6.by_phone";
    case "system":
      return "chats6.by_system";
    default:
      return null;
  }
}

/**
 * What the page may say about who answers (planner, 28 Dec 2026, honesty): "waits" = automatic replies are off on the platform (the API's `auto_reply_available` is false on every chat, or the sending switch is off): every message waits for the owner;
 * "shopoff" = the platform answers but this business' own switch is off (the Owner can switch it on in Settings); "normal" = the assistant answers and the owner approves what matters. A part that could not be read says nothing new ("normal" only when nothing says otherwise).
 */
export type ReplyMode = "normal" | "waits" | "shopoff";
export function replyMode(settings: { platform_switch_on: boolean; auto_send_enabled: boolean } | null, rows: readonly { autoReplyAvailable?: boolean }[]): ReplyMode {
  if (settings && settings.platform_switch_on && !settings.auto_send_enabled) return "shopoff";
  if (settings?.platform_switch_on === false) return "waits";
  return rows.length > 0 && !rows.some((r) => r.autoReplyAvailable === true) ? "waits" : "normal";
}

/** The assistant's switch for one chat: the owner's choice (kept in the browser's cookie while the API has no way to save it) wins over what the API says; no word anywhere = on. */
export function assistantOn(apiSays: boolean | null | undefined, offHere: readonly string[], leadId: string): boolean {
  if (offHere.includes(leadId)) return false;
  return apiSays ?? true;
}
