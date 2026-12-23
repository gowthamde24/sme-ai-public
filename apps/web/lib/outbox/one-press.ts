import { ApiRequestError } from "@/lib/api/client";
import { approveOutboxMessage, getOutboxMessage, type OutboxMessage } from "@/lib/api/outbox";

/**
 * One press sends a person's OWN words (planner + C1, 23 Dec 2026): when the Owner or an Admin types a reply (or a saree's caption) and presses Send, the message is first SAVED in the outbox as always; only when the API's answer says it waits for
 * nobody but a person's OK, with NO flag at all, written by a person (`source` owner), is the existing approve called on that same message (the API re-checks the blocks there: consent, STOP, suppression, state; quiet hours queue it for the
 * morning, and the screen says the time). Decided on the API's answer, never on a check in the browser. A money, promise or complaint flag, flags that are missing or unknown, a block, the model's doubt: the message stays waiting and says why.
 *
 * Review of #1716 (23 Dec):
 * - A message that is not a reply (a catalogue photo is `info`) is not held by the API for a closed 24 hours, so the caller passes `windowOpen`: closed or unknown = it stays waiting (approving it would only fail for good at WhatsApp).
 * - A clear refusal of the approve (403: Sales, or the second factor, `mfa`) = it is still waiting. Any other failure may have taken effect: the message is READ AGAIN and its real state is said; if that read fails too, `unconfirmed`
 *   ("We could not confirm it. Check the chat before sending again"), never "waiting", so nobody sends it twice.
 * SERVER ONLY.
 */
export const ONE_PRESS_REASONS = ["auto_off", "category_other"] as const;
export type OnePress = { message: OutboxMessage; note: "mfa" | "unconfirmed" | "window_closed" | null };

export function mayOnePress(m: { status?: unknown; reason?: unknown; flags?: unknown; source?: unknown; model_flagged?: unknown; uncertain?: unknown; edited_at?: unknown }): boolean {
  return (
    m.status === "needs_approval" &&
    Array.isArray(m.flags) &&
    m.flags.length === 0 &&
    (ONE_PRESS_REASONS as readonly unknown[]).includes(m.reason) &&
    m.source === "owner" &&
    m.model_flagged !== true &&
    m.uncertain !== true &&
    m.edited_at === null // nobody changed the words after they were saved (recheck N7)
  );
}

export async function sendIfPlain(token: string, tenantId: string, m: OutboxMessage, opts: { windowOpen?: () => Promise<boolean | null> } = {}): Promise<OnePress> {
  if (!mayOnePress(m)) return { message: m, note: null };
  if (opts.windowOpen) {
    const open = await opts.windowOpen().catch(() => null);
    if (open !== true) return { message: m, note: open === false ? "window_closed" : null }; // the screen says the real reason (recheck N5)
  }
  try {
    return { message: (await approveOutboxMessage(token, tenantId, m.id)).message, note: null };
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 403) return { message: m, note: error.code === "mfa_required" ? "mfa" : null };
    try {
      return { message: await getOutboxMessage(token, tenantId, m.id), note: null };
    } catch {
      return { message: m, note: "unconfirmed" };
    }
  }
}
