/**
 * The phone number's next rent when the balance will not cover it (app audit 22 Dec, item 12; C1's #1709: `next_rent_paise`, `next_rent_due_on`, `rent_shortfall_paise` at the top of `GET /numbers` and of
 * `GET /billing/balance`). DISPLAY ONLY and the API's own numbers: the web adds, subtracts and counts nothing (except the amount to add, rounded up to what can be typed: rentToAddPaise). A warning is drawn only when the API says the balance is short (`rent_shortfall_paise` above 0)
 * and sends the rent and its day; any field missing or of another type = no warning (the page as it was). Pure.
 */
export type RentDue = { duePaise: number; /** the API's day in India, YYYY-MM-DD, as sent */ dueOn: string; /** what to add, as sent (C1 includes what is owed: a top-up pays the debt first) */ shortfallPaise: number; /** C1's `rent_overdue` (#1709 head 0b198a9f): true = the day has passed in India, false on the day itself; absent = an older API */ overdue?: boolean };

const MAX = 100_000_000_00; // ₹10 crore in paise
const paise = (v: unknown): number | null => (typeof v === "number" && Number.isSafeInteger(v) && v > 0 && v <= MAX ? v : null);
const DAY = /^(\d{4})-(\d{2})-(\d{2})$/;

export function parseRentDue(json: unknown): RentDue | null {
  const next = parseNextRent(json);
  return next !== null && next.shortfallPaise > 0 ? next : null;
}

/**
 * The next payment for the phone number whether or not the balance covers it (Billing's bar): the same three fields, where a shortfall of exactly 0 means "covered". Null for a shop without a number that renews
 * (the API sends no amount and no day then), and for any field missing or odd: never guessed.
 */
export function parseNextRent(json: unknown): RentDue | null {
  if (typeof json !== "object" || json === null || Array.isArray(json)) return null;
  const o = json as Record<string, unknown>;
  const short = o.rent_shortfall_paise === 0 ? 0 : paise(o.rent_shortfall_paise);
  const due = paise(o.next_rent_paise);
  const on = typeof o.next_rent_due_on === "string" ? DAY.exec(o.next_rent_due_on) : null;
  if (short === null || due === null || !on) return null;
  const [, y, m, d] = on.map(Number);
  if (m < 1 || m > 12 || d < 1 || d > 31 || y < 2000) return null;
  return { duePaise: due, dueOn: on[0], shortfallPaise: short, ...(typeof o.rent_overdue === "boolean" ? { overdue: o.rent_overdue } : {}) };
}

/** The API's day split into its three parts for the date words (no calendar arithmetic). */
export function dueParts(dueOn: string): { y: number; m: number; d: number } {
  const [y, m, d] = dueOn.split("-").map(Number);
  return { y, m, d };
}

/** How much of the next payment is in the balance now: the amount less the API's shortfall, never below 0 (a debt is paid first, so the shortfall can be more than the payment). */
export const rentHavePaise = (rent: RentDue): number => Math.max(0, rent.duePaise - rent.shortfallPaise);

/** Whole days from today in India to the API's day; negative once it has passed. */
export const daysToRent = (rent: RentDue, now: Date = new Date()): number => Math.round((Date.parse(rent.dueOn) - Date.parse(indiaToday(now))) / 86_400_000);

/** Today's day in India (Asia/Kolkata) as YYYY-MM-DD, for comparing with the API's day as text (no calendar arithmetic). */
export function indiaToday(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

/** The day is before today in India: the rent was due already (review of #1713: never "add before then" for a day that has passed). Today itself is not past. */
export const rentPast = (dueOn: string, now: Date = new Date()): boolean => dueOn < indiaToday(now);

/** Was the rent due already? The API's own `rent_overdue` when it sends a true/false; only without it (an older API) the India date compared here. */
export const rentOverdue = (rent: RentDue, now: Date = new Date()): boolean => rent.overdue ?? rentPast(rent.dueOn, now);

/**
 * What the warning asks the owner to add (review of #1713), from the API's `rent_shortfall_paise` (C1 includes any debt in it): rounded UP to whole rupees, and never below the smallest top-up the
 * Add credits box accepts (`custom_min_rupees` of GET /credits/topup-options; null = not known, then only the rounding), so the amount can be typed as it is. The only arithmetic on the API's numbers.
 */
export function rentToAddPaise(shortfallPaise: number, minRupees: number | null = null): number {
  const up = Math.ceil(shortfallPaise / 100) * 100;
  return minRupees !== null && Number.isSafeInteger(minRupees) && minRupees > 0 ? Math.max(up, minRupees * 100) : up;
}
