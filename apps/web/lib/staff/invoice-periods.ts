/**
 * The periods of the staff invoice register, in India time: a month, a quarter or a financial year (April to March), or two dates. Pure. The API takes at most 366 days, which a financial year fits.
 * The address carries `?period=month&month=2026-11`, `?period=quarter&fy=2026&quarter=3`, `?period=fy&fy=2026` or `?period=dates&from=..&to=..`; anything else is this month.
 */
export type PeriodKind = "month" | "quarter" | "fy" | "dates";
export type Period = { kind: PeriodKind; from: string; to: string; label: string; month: string; fy: number; quarter: 1 | 2 | 3 | 4; /** the address's own part for this period */ query: Record<string, string> };

const pad = (n: number): string => String(n).padStart(2, "0");
const lastDay = (y: number, m: number): number => new Date(Date.UTC(y, m, 0)).getUTCDate();
const iso = (y: number, m: number, d: number): string => `${y}-${pad(m)}-${pad(d)}`;
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const validDate = (v: string): boolean => /^\d{4}-\d{2}-\d{2}$/.test(v) && !Number.isNaN(Date.parse(`${v}T00:00:00Z`)) && new Date(`${v}T00:00:00Z`).toISOString().startsWith(v);

export function istToday(now: Date): { year: number; month: number; day: number } {
  const [year, month, day] = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(now).split("-").map(Number);
  return { year, month, day };
}
export const fyName = (fy: number): string => `${fy}-${pad((fy + 1) % 100)}`;
const quarterMonths = (q: 1 | 2 | 3 | 4): [number, number, number] => [q === 4 ? 1 : q * 3 + 1, q === 4 ? 3 : q * 3 + 3, q === 4 ? 1 : 0]; // first month, last month, years after the FY's first

export function readPeriod(params: Record<string, string | undefined>, now: Date): Period {
  const t = istToday(now);
  const thisFy = t.month >= 4 ? t.year : t.year - 1;
  const thisQuarter = (t.month >= 4 ? Math.floor((t.month - 4) / 3) + 1 : 4) as 1 | 2 | 3 | 4;
  const month = /^20\d{2}-(0[1-9]|1[0-2])$/.test(params.month ?? "") ? (params.month as string) : `${t.year}-${pad(t.month)}`;
  const fy = /^20\d{2}$/.test(params.fy ?? "") ? Number(params.fy) : thisFy;
  const quarter = (/^[1-4]$/.test(params.quarter ?? "") ? Number(params.quarter) : thisQuarter) as 1 | 2 | 3 | 4;
  const base = { month, fy, quarter };
  if (params.period === "quarter") {
    const [m1, m2, later] = quarterMonths(quarter);
    const y = fy + later;
    return { ...base, kind: "quarter", from: iso(y, m1, 1), to: iso(y, m2, lastDay(y, m2)), label: `Q${quarter} of FY ${fyName(fy)} (${MONTHS[m1 - 1].slice(0, 3)} to ${MONTHS[m2 - 1].slice(0, 3)} ${y})`, query: { period: "quarter", fy: String(fy), quarter: String(quarter) } };
  }
  if (params.period === "fy") return { ...base, kind: "fy", from: iso(fy, 4, 1), to: iso(fy + 1, 3, 31), label: `Financial year ${fyName(fy)}`, query: { period: "fy", fy: String(fy) } };
  if (params.period === "dates") {
    const from = params.from ?? "";
    const to = params.to ?? "";
    const days = validDate(from) && validDate(to) ? (Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000 + 1 : 0;
    if (days >= 1 && days <= 366) return { ...base, kind: "dates", from, to, label: `${from} to ${to}`, query: { period: "dates", from, to } };
  }
  const [y, m] = month.split("-").map(Number);
  return { ...base, kind: "month", from: iso(y, m, 1), to: iso(y, m, lastDay(y, m)), label: `${MONTHS[m - 1]} ${y}`, query: { period: "month", month } };
}
