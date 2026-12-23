const LOCALE: Record<string, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN" };
/** A date in plain words in India time, in the person's language: "10 Dec, 12 am" (never "2026-12-10 0:00"). The minutes only when they are not zero. */
export function plainWhen(iso: string, lang: string = "en"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const zone = "Asia/Kolkata";
  const minute = Number(new Intl.DateTimeFormat("en-GB", { timeZone: zone, minute: "numeric" }).format(d));
  return new Intl.DateTimeFormat(LOCALE[lang] ?? "en-IN", { timeZone: zone, day: "numeric", month: "short", hour: "numeric", ...(minute === 0 ? {} : { minute: "2-digit" }), hour12: true }).format(d);
}

/** A day in plain words in India time: "24 Dec" (the end of the allowance period: its hour says nothing to a shop). */
export function plainDay(iso: string, lang: string = "en"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return new Intl.DateTimeFormat(LOCALE[lang] ?? "en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" }).format(d);
}
