import { dayText } from "../date-words";

const IST_MS = 5.5 * 60 * 60 * 1000;

/**
 * A calendar day the way the app writes it everywhere else ("1 Jun 2026", in the person's language), for the education pages and the ledger (30 Dec 2026: they showed "2026-06-01" and "From 2026-06-01 to 2026-12-30"). The language comes from the page's words
 * (`vi.lang.code`, put there by `eduWords` and `dueWords`). A plain day (YYYY-MM-DD) is written as it is; a time stamp (with a time and a zone) is written as the INDIA day it falls on (a UTC time of 02:00 India is the day before in UTC: 31 Dec 20:30Z is 1 Jan);
 * anything else is returned as it is.
 */
export function eduDay(words: Readonly<Record<string, string>>, iso: string | null | undefined): string {
  const plain = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso ?? "");
  let y: number, m: number, d: number;
  if (plain) {
    [y, m, d] = [Number(plain[1]), Number(plain[2]), Number(plain[3])];
  } else if (iso && /^\d{4}-\d{2}-\d{2}T/.test(iso) && !Number.isNaN(Date.parse(iso))) {
    const ist = new Date(Date.parse(iso) + IST_MS); // (a time stamp without a zone reads as UTC, like the API's own)
    [y, m, d] = [ist.getUTCFullYear(), ist.getUTCMonth() + 1, ist.getUTCDate()];
  } else return iso ?? "";
  return dayText(words["vi.lang.code"] ?? "en", y, m, d, { month: "short", year: true });
}
