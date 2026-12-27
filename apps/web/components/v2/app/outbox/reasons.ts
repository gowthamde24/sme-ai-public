import { OUTBOX_TABS, type OutboxMessage, type OutboxReason, type OutboxTabName } from "@/lib/api/outbox";

/** The word key of every reason a message is in the state it is in (`outbox.reason.<reason>` in the string store). */
export const reasonKey = (r: OutboxReason) => `outbox.reason.${r}`;

/**
 * The colour of a state's chip: a message that waits for a person is amber, one that is held or queued is blue, one that went is green, one that did not (blocked or failed) is red. The chip says WHY in plain words
 * (`outbox.reason.*`), so the colour is only a hint: nothing is said by colour alone.
 */
export function toneOf(m: Pick<OutboxMessage, "status">): string {
  switch (m.status) {
    case "needs_approval":
      return "bg-amber-bg text-amber-text";
    case "queued":
      return "bg-info-bg text-info-text";
    case "sent":
      return "bg-green-bg text-green-text";
    default:
      return "bg-red-bg text-red-text";
  }
}

/** The four tabs, named as the API names them (`GET /outbox/messages?tab=`: blocked also holds the messages that failed). */
export const TABS = OUTBOX_TABS;
export type OutboxTab = OutboxTabName;

const plain = (l: string): string => l.replace(/[*_~]/g, "").replace(/[\s.!:,-]+$/u, "").trim().toLowerCase();
/** A heading and not a sentence: short, no digit, no mark that ends or continues a sentence ("Lakshmi Silks" above the words of a visit confirmation). */
const heading = (l: string): boolean => l.length <= 60 && !/\d/.test(l) && !/[.!?,:;।]\s*$/u.test(l);

/**
 * What the list shows of a message: its first two lines that say something (owner, 27 Dec 2026: the card of a visit confirmation showed only the shop's own name). The business's name above the words, or a heading like it, is left out while more follows. Pure.
 */
export function previewOf(text: string, shop = ""): string {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter((l) => l !== "");
  while (lines.length > 1 && (plain(lines[0]) === plain(shop) || heading(lines[0]))) lines.shift();
  // a greeting alone ("Hello Ravi,") says nothing yet: the next line comes with it; a whole sentence is enough
  return (/[.?।]$/u.test(lines[0] ?? "") ? lines.slice(0, 1) : lines.slice(0, 2)).join(" ");
}

/** The one plain sentence that says why a blocked message did not go: WhatsApp's own reason when it gave one, else the rule that held it. */
export const whyBlocked = (m: Pick<OutboxMessage, "status" | "reason" | "failure_code">): string | null =>
  m.status !== "blocked" && m.status !== "failed" ? null : m.failure_code ? `outbox.failure.${m.failure_code}` : `outbox.blocked.${m.reason}`;

export type BlockedStep = { word: string; path: string };
/**
 * What the shop can do about a blocked message, when there is something: a word key and the place inside the workspace. null = nothing to do here (the customer said stop, the record was erased, a person decided). Settings and connections are the Owner's and an
 * Admin's: Sales gets the chat, or nothing.
 */
export function stepFor(m: Pick<OutboxMessage, "status" | "reason" | "failure_code" | "lead_id">, manages: boolean): BlockedStep | null {
  if (m.status !== "blocked" && m.status !== "failed") return null;
  if (["stopped", "erased", "owner_rejected"].includes(m.reason)) return null;
  if (m.failure_code === "not_configured") return manages ? { word: "outbox.do.whatsapp", path: "/integrations/whatsapp" } : null;
  if (m.reason === "no_opt_in") return { word: "outbox.do.consent", path: `/customers/${m.lead_id}` };
  if (m.reason === "no_phone" || m.reason === "no_contact") return { word: "outbox.do.number", path: `/leads/${m.lead_id}` };
  if (["daily_limit", "auto_off", "switch_off"].includes(m.reason)) return manages ? { word: "outbox.do.settings", path: "/settings?section=agent" } : null;
  return { word: "outbox.do.chat", path: `/chats/${m.lead_id}` };
}
