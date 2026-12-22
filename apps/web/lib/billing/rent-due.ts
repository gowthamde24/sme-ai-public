/**
 * The phone number's next rent when the balance will not cover it (app audit 22 Dec, item 12; C1's #1709: `next_rent_paise`, `next_rent_due_on`, `rent_shortfall_paise` at the top of `GET /numbers` and of
 * `GET /billing/balance`). DISPLAY ONLY and the API's own numbers: the web adds, subtracts and counts nothing. A warning is drawn only when the API says the balance is short (`rent_shortfall_paise` above 0)
 * and sends the rent and its day; any field missing or of another type = no warning (the page as it was). Pure.
 */
export type RentDue = { duePaise: number; /** the API's day in India, YYYY-MM-DD, as sent */ dueOn: string; shortfallPaise: number };

const MAX = 100_000_000_00; // ₹10 crore in paise
const paise = (v: unknown): number | null => (typeof v === "number" && Number.isSafeInteger(v) && v > 0 && v <= MAX ? v : null);
const DAY = /^(\d{4})-(\d{2})-(\d{2})$/;

export function parseRentDue(json: unknown): RentDue | null {
  if (typeof json !== "object" || json === null || Array.isArray(json)) return null;
  const o = json as Record<string, unknown>;
  const short = paise(o.rent_shortfall_paise);
  const due = paise(o.next_rent_paise);
  const on = typeof o.next_rent_due_on === "string" ? DAY.exec(o.next_rent_due_on) : null;
  if (short === null || due === null || !on) return null;
  const [, y, m, d] = on.map(Number);
  if (m < 1 || m > 12 || d < 1 || d > 31 || y < 2000) return null;
  return { duePaise: due, dueOn: on[0], shortfallPaise: short };
}

/** The API's day split into its three parts for the date words (no calendar arithmetic). */
export function dueParts(dueOn: string): { y: number; m: number; d: number } {
  const [y, m, d] = dueOn.split("-").map(Number);
  return { y, m, d };
}
