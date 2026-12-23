import type { RentDue } from "./rent-due";

/**
 * Every payment of the next 31 days on `GET /billing/balance` (`payments_due`, 23 Dec 2026; docs/contracts/pricing-v2.md): the phone numbers and the extra lines, the sum of the next 7 days (`soon`)
 * and the first day after them with a payment (`later`). DISPLAY ONLY: the API adds up and says what is missing, the web writes it down. An older API sends no such field: null, and the card is the one from next_rent_*. Pure.
 */
export type PaymentKind = "number" | "channel";
export type Payment = { kind: PaymentKind; dueOn: string; paise: number; overdue: boolean };
export type PaymentGroup = { dueOn: string; lastDueOn: string; paise: number; shortfallPaise: number; overdue: boolean; kinds: readonly PaymentKind[] };
/** `complete` false: something could not be read just now, so nothing may be called covered */
export type PaymentsDue = { complete: boolean; items: readonly Payment[]; soon: PaymentGroup | null; later: PaymentGroup | null };

const MAX = 100_000_000_00;
const DAY = /^20\d{2}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;
const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isDay = (v: unknown): v is string => typeof v === "string" && DAY.test(v);
const isPaise = (v: unknown, min: number): v is number => typeof v === "number" && Number.isSafeInteger(v) && v >= min && v <= MAX;
const isKind = (v: unknown): v is PaymentKind => v === "number" || v === "channel";

/** undefined = odd (then the whole field counts as not sent) */
function group(v: unknown): PaymentGroup | null | undefined {
  if (v === null) return null;
  if (!isRec(v) || !isDay(v.due_on) || !isDay(v.last_due_on) || !isPaise(v.amount_paise, 1) || !isPaise(v.shortfall_paise, 0) || typeof v.overdue !== "boolean") return undefined;
  if (!Array.isArray(v.kinds) || !v.kinds.every(isKind)) return undefined;
  return { dueOn: v.due_on, lastDueOn: v.last_due_on, paise: v.amount_paise, shortfallPaise: v.shortfall_paise, overdue: v.overdue, kinds: v.kinds };
}

export function parsePaymentsDue(json: unknown): PaymentsDue | null {
  const x = isRec(json) ? json.payments_due : null;
  if (!isRec(x) || typeof x.complete !== "boolean" || !Array.isArray(x.items) || x.items.length > 500) return null;
  const [soon, later] = [group(x.soon), group(x.later)];
  if (soon === undefined || later === undefined) return null;
  const items: Payment[] = [];
  for (const i of x.items) {
    if (!isRec(i) || !isKind(i.kind) || !isDay(i.due_on) || !isPaise(i.amount_paise, 1) || typeof i.overdue !== "boolean") return null;
    items.push({ kind: i.kind, dueOn: i.due_on, paise: i.amount_paise, overdue: i.overdue });
  }
  return { complete: x.complete, items, soon, later };
}

/** One day's or the week's payment as the card's bar and sentence read it. */
export const asRentDue = (g: PaymentGroup): RentDue => ({ duePaise: g.paise, dueOn: g.dueOn, shortfallPaise: g.shortfallPaise, overdue: g.overdue });

/** The payment that comes first, for "how long the balance lasts"; null = none known. */
export const firstPayment = (p: PaymentsDue): RentDue | null => (p.soon ? asRentDue(p.soon) : p.later ? asRentDue(p.later) : null);
