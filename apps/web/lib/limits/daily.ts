/**
 * The most messages one customer gets in a day: the shop's own choice (owner, 27 Dec 2026: "user can set up as he needs because it's their money"). Any whole number from 1, or no limit, which is `null` on the wire
 * (`outbox_settings.per_customer_daily_limit`). In a form the value is a string: the digits, or NO_LIMIT. Pure and client-safe.
 */
export const USUAL_PER_DAY = 10;
/** the technical end, the same as the API's and the database's */
export const DAILY_MAX = 1_000_000;
export const NO_LIMIT = "none";
/** not a value: the choice that opens the field for a number of one's own */
export const OWN = "own";
const CHOICES = [3, 5, 10, 20, 50, 100];

/** A limit as the API gives and takes it. `undefined` is not one: a missing value is never read as "no limit". */
export const isDailyLimit = (v: unknown): v is number | null => v === null || (typeof v === "number" && Number.isInteger(v) && v >= 1 && v <= DAILY_MAX);

export const dailyToForm = (v: number | null): string => (v === null ? NO_LIMIT : String(v));

/** What a form holds, as the API takes it; `undefined` = not a limit (it cannot be saved). */
export function dailyFromForm(s: string): number | null | undefined {
  if (s === NO_LIMIT) return null;
  const clean = s.trim();
  if (!/^\d{1,7}$/.test(clean)) return undefined;
  const n = Number(clean);
  return isDailyLimit(n) ? n : undefined;
}

/** The choices: the usual ones, the saved number when it is another one, no limit, and a number of one's own. */
export function dailyChoices(saved: string): string[] {
  const n = dailyFromForm(saved);
  const list = typeof n === "number" && !CHOICES.includes(n) ? [...CHOICES, n].sort((a, b) => a - b) : CHOICES;
  return [...list.map(String), NO_LIMIT, OWN];
}

/** 1000 -> "1,000", 100000 -> "1,00,000". */
export const dailyNumber = (n: number): string => n.toLocaleString("en-IN");

/** The words of one choice. */
export function dailyText(o: string, t: (key: string, vars?: Record<string, string>) => string): string {
  if (o === NO_LIMIT) return t("agentset.limit.none");
  if (o === OWN) return t("agentset.limit.own");
  const n = dailyNumber(Number(o));
  return Number(o) === USUAL_PER_DAY ? t("agentset.limit.rec", { n }) : n;
}
