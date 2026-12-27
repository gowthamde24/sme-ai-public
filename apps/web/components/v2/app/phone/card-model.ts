import type { AnsweredLine, AnsweredLines } from "@/lib/employees/copy";
import { rentOverdue, type RentDue } from "@/lib/billing/rent-due";
import type { NumberHistory } from "@/lib/phone-picker/history";
import type { PlannedNumber } from "@/lib/phone-picker/renewal";
import { callsPaused, type NumberType, type OwnNumber } from "@/lib/phone-picker/types";

import type { Tone } from "./Badge";

/** One card of the Phone numbers page: one number, with what each list of the API knows about it (the numbers, their renewal, who answers them). */
export type CardNumber = { readonly number: string; readonly display: string; readonly type: NumberType | null; readonly own: OwnNumber | null; readonly plan: PlannedNumber | null; readonly line: AnsweredLine | null };

/** The lists put together: one entry per number, in the order of the numbers list; a number only another list knows (released, or an older API) still has its card. */
export function cardNumbers(own: readonly OwnNumber[], plan: readonly PlannedNumber[], answered: AnsweredLines | null): CardNumber[] {
  const lines = answered?.lines ?? [];
  const lineOf = (n: { id?: string | null; display: string }) => lines.find((l) => (n.id && l.id === n.id) || l.display === n.display) ?? null;
  const cards: CardNumber[] = own.map((n) => ({ number: n.number, display: n.display, type: n.type, own: n, plan: plan.find((p) => p.number === n.number) ?? null, line: lineOf(n) }));
  for (const p of plan) if (!cards.some((c) => c.number === p.number)) cards.push({ number: p.number, display: p.display, type: p.type, own: null, plan: p, line: lineOf(p) });
  for (const l of lines) if (!cards.some((c) => c.line?.id === l.id)) cards.push({ number: l.display.replace(/\s/g, ""), display: l.display, type: null, own: null, plan: null, line: l });
  return cards;
}

export type BadgeWord = "on" | "setup" | "verify" | "stopped" | "pay";
export type Stand = { badge: BadgeWord; tone: Tone; /** the key of the sentence under the number; null = the badge, the line of who answers or the notice above the cards say it all */ line: string | null };
const TONES: Record<BadgeWord, Tone> = { on: "green", setup: "amber", verify: "amber", stopped: "grey", pay: "red" };

const indiaDay = (iso: string): string => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(iso));

/** Is the money for THIS number missing: on hold or in its days of grace, or the shop's rent is overdue and it is this number's (the only one, or the one paid until that day). Never guessed among several. */
export function paymentNeeded(c: CardNumber, count: number, rent: RentDue | null, history: NumberHistory | undefined): boolean {
  if (c.plan?.lifecycle === "held" || history?.rent?.status === "held" || history?.rent?.status === "grace") return true;
  if (!rent || !rentOverdue(rent)) return false;
  return count === 1 || (!!c.own?.paidUntil && indiaDay(c.own.paidUntil) === rent.dueOn);
}

/**
 * ONE phone rule (planner, 19 Dec 2026): everything follows phone_number_state; "answers" is said only once a call proved it (`proven` false = calls are on but not proven yet; undefined = an older API).
 * `paused` = the business is paused, so nobody answers (said once above the cards); `kyc` = the business is still being verified: "needed" the owner has something to do, "checking" it was sent.
 */
export function standOf(c: CardNumber, { proven, paused = false, pay = false, kyc = null, whoShown = false }: { proven?: boolean; paused?: boolean; pay?: boolean; kyc?: "needed" | "checking" | null; /** the card has its own line "Vijaya answers now" */ whoShown?: boolean }): Stand {
  const said = (badge: BadgeWord, line: string | null): Stand => ({ badge, tone: TONES[badge], line });
  if (c.plan?.lifecycle === "released") return said("stopped", null); // its renewal line says "Released."
  const state = c.own?.state ?? (c.line?.callsOn === false ? "calls_off" : "calls_on");
  if (state === "getting_ready") return said("setup", c.own?.readyHint ? `phn.calls.getting.${c.own.readyHint}` : "phn.calls.getting");
  // C1's #1709: `takes_real_calls: false` while the business is checked = "calls are paused"; `true` = it takes calls already, so nothing says it does not
  if (state === "kyc_pending") return said(kyc === "checking" ? "setup" : "verify", callsPaused(c.own) ? (kyc ? null : "pick.paused") : c.own?.takesRealCalls === true ? null : "phn.calls.pending"); // on the verification page the note under the card says it once
  const on = state === "calls_on";
  const line = !on ? "phn.calls.off" : paused ? null : proven === false ? "phn.calls.checking" : whoShown ? null : "phn.calls.on";
  if (kyc) return said(kyc === "checking" ? "setup" : "verify", line);
  if (pay) return said("pay", line);
  return said(on && !paused ? "on" : "stopped", line);
}
