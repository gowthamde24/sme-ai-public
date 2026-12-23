import type { LimitsOut } from "@/lib/api/limits";

import { hourWords, minuteWords } from "./model";

/** The law's window for calls, in minutes after midnight (10:00 to 21:00). Used only when the API does not send `effective` yet; the API's own answer wins. */
const LEGAL = { from: 600, to: 1260 };
/** The ONE line about the night: no messages inside the quiet hours, no calls outside the call hours (already cut to the law's window). */
export function nightWords(limits: LimitsOut | null, t: (k: string, v?: Record<string, string>) => string): string | null {
  if (!limits) return null;
  const e = limits.effective;
  const messages = e?.messages ?? (limits.messageHours ? { start: limits.messageHours.start, end: limits.messageHours.end } : null);
  const calls = e?.calls ?? (limits.callHours ? { from: Math.max(limits.callHours.from, LEGAL.from), to: Math.min(limits.callHours.to, LEGAL.to) } : null);
  const parts: string[] = [];
  if (messages) parts.push(t("sg.v.night.messages", { from: hourWords(messages.start), to: hourWords(messages.end) }));
  if (calls) parts.push(calls.to > calls.from ? t("sg.v.night.calls", { from: minuteWords(calls.from), to: minuteWords(calls.to) }) : t("sg.v.night.nocalls"));
  return parts.length > 0 ? parts.join(" ") : null;
}


/**
 * Under rule 2 of "Before you start calling" (which keeps the law's 10:00 to 21:00 and is not changed): the hours THIS business's calls really go out, from the API's own `effective` window, only when they are narrower than the law's
 * (app audit 22 Dec, item 22: the rules said 10:00 to 21:00 while Settings said 10 am to 7 pm). null = nothing to add (no read, the law's own window, or no window at all).
 */
export function ownCallHours(limits: LimitsOut | null, t: (k: string, v?: Record<string, string>) => string): string | null {
  const c = limits?.effective?.calls;
  if (!c || c.to <= c.from || (c.from === LEGAL.from && c.to === LEGAL.to)) return null;
  return t("calling.rules.own", { from: minuteWords(c.from), to: minuteWords(c.to) });
}
