import { approveOutboxMessage, type OutboxMessage } from "@/lib/api/outbox";

/**
 * One press sends a person's OWN words (planner + C1, 23 Dec 2026): when the Owner or an Admin types a reply (or a saree's caption) and presses Send, the message is first SAVED in the outbox as always; only when the API's answer says it waits for
 * nobody but a person's OK, with NO flag at all, is the existing approve called on that same message (the API re-checks the blocks there: consent, STOP, suppression, state; quiet hours queue it for the morning). Decided on the API's answer, never
 * on a check in the browser. A money, promise or complaint flag, flags that are missing or unknown, a block, quiet hours, a model's doubt: the message stays waiting and says why, as before. A refused approve (Sales, the second factor, a race)
 * also leaves it waiting. SERVER ONLY.
 */
export const ONE_PRESS_REASONS = ["auto_off", "category_other"] as const;

export function mayOnePress(m: { status?: unknown; reason?: unknown; flags?: unknown }): boolean {
  return m.status === "needs_approval" && Array.isArray(m.flags) && m.flags.length === 0 && (ONE_PRESS_REASONS as readonly unknown[]).includes(m.reason);
}

/** The saved message, or what the approve made of it. Never throws for the approve: the save already happened, and a waiting message is the safe answer. */
export async function sendIfPlain(token: string, tenantId: string, m: OutboxMessage): Promise<OutboxMessage> {
  if (!mayOnePress(m)) return m;
  try {
    return (await approveOutboxMessage(token, tenantId, m.id)).message;
  } catch {
    return m;
  }
}
