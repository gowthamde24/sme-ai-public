import type { ThreadItem } from "@/lib/api/whatsapp";
import { goesWhen } from "@/lib/chats/when";

/**
 * A message held for the night (owner, 25 Dec 2026: "Held for later" gave no time): "Goes tomorrow at 9:00 in the morning" / "today at 9:00" with the API's goes_at; with the quiet-hours reason but no time: "Waits for the morning, then
 * goes by itself". null = not held for the night (the usual state word is shown).
 */
export function nightLine(m: Pick<ThreadItem, "status" | "reason" | "goesAt" | "holdReason">, t: (k: string, v?: Record<string, string | number>) => string): string | null {
  // WhatsApp will not take it in the morning (the customer last wrote more than 24 hours ago): it does not go by itself, so no promise (hold_reason window_closed; also on a message already closed as failed)
  if (m.holdReason === "window_closed") return t("wa.goes.window");
  if (m.status !== "queued") return null;
  const when = m.goesAt ? goesWhen(m.goesAt) : null;
  if (when) return t(when.day === "today" ? "wa.goes.today" : when.day === "tomorrow" ? "wa.goes.tomorrow" : "wa.goes.at", { time: when.time });
  // hold_reason says it; the older `reason` still does when the new word is absent; an unknown word promises nothing
  return m.holdReason === "quiet_hours" || (!m.holdReason && m.reason === "quiet_hours") ? t("wa.goes.morning") : null;
}
