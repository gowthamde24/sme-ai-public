import type { ThreadItem } from "@/lib/api/whatsapp";
import { goesWhen } from "@/lib/chats/when";

/**
 * A message held for the night (owner, 25 Dec 2026: "Held for later" gave no time): "Goes tomorrow at 9:00 in the morning" / "today at 9:00" with the API's goes_at; with the quiet-hours reason but no time: "Waits for the morning, then
 * goes by itself". null = not held for the night (the usual state word is shown).
 */
export function nightLine(m: Pick<ThreadItem, "status" | "reason" | "goesAt">, t: (k: string, v?: Record<string, string | number>) => string): string | null {
  if (m.status !== "queued") return null;
  const when = m.goesAt ? goesWhen(m.goesAt) : null;
  if (when) return t(when.day === "today" ? "wa.goes.today" : when.day === "tomorrow" ? "wa.goes.tomorrow" : "wa.goes.at", { time: when.time });
  return m.reason === "quiet_hours" ? t("wa.goes.morning") : null;
}
