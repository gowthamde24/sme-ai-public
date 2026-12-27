/**
 * A visit's day and time for a row that must say WHAT changes ("Mon 28 Dec, 11 am", "Tue 29 Dec, 4:30 pm"), in India time and in the person's language (the weekday and month words come from the locale; the minutes are left
 * out on the hour). Used by Today's "a caller wants to move or cancel a visit".
 */
const LOCALE: Record<string, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN" };

export function visitWhen(iso: string, lang: string): string {
  const d = new Date(iso);
  const loc = LOCALE[lang] ?? "en-IN";
  const day = new Intl.DateTimeFormat(loc, { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short" })
    .formatToParts(d)
    .filter((p) => p.type === "weekday" || p.type === "day" || p.type === "month")
    .map((p) => p.value)
    .join(" ");
  const time = new Intl.DateTimeFormat(loc, { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", hour12: true }).format(d).replace(/[:.]00(?=\s)/, "");
  return `${day}, ${time}`;
}
