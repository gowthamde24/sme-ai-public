import { dayText } from "../date-words";

/**
 * A calendar day the way the app writes it everywhere else ("1 Jun 2026", in the person's language), for the education pages (30 Dec 2026: they showed "2026-06-01" and "From 2026-06-01 to 2026-12-30"). The language comes from the page's words
 * (`vi.lang.code`, put there by `eduWords`); a text that is not a plain YYYY-MM-DD day is returned as it is.
 */
export function eduDay(words: Readonly<Record<string, string>>, iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  if (!m) return iso ?? "";
  return dayText(words["vi.lang.code"] ?? "en", Number(m[1]), Number(m[2]), Number(m[3]), { month: "short", year: true });
}
