/**
 * When a message held for the night goes (owner, 25 Dec 2026: "Held for later" said no time): the day and the hour in India time, the shop's clock. "today" when it goes on the same Indian day (after midnight), "tomorrow" the
 * next day, "later" anything else (the screen then says only the time). Pure.
 */
const IST = "Asia/Kolkata";
const day = (ms: number): string => new Intl.DateTimeFormat("en-CA", { timeZone: IST, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
export function goesWhen(goesAt: string, now: number = Date.now()): { day: "today" | "tomorrow" | "later"; time: string } | null {
  const at = Date.parse(goesAt);
  if (Number.isNaN(at) || at <= now) return null;
  const time = new Intl.DateTimeFormat("en-GB", { timeZone: IST, hour: "numeric", minute: "2-digit", hour12: false }).format(new Date(at));
  const d = day(at);
  return { day: d === day(now) ? "today" : d === day(now + 86_400_000) ? "tomorrow" : "later", time };
}

/** A message the customer deleted: the API's kind, or the placeholder texts (from before the kind: "[revoke]"). */
export const isDeleted = (kind: string | null | undefined, text: string | null | undefined): boolean => kind === "deleted" || /^\s*\[(revoke|message deleted)\]\s*$/i.test(text ?? "");
