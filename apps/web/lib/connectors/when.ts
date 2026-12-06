/** "2 hours ago" in the person's language (Intl, nothing to load). `now` is a parameter so a test can fix it. Pure. */
export function whenWords(iso: string, lang: string, now: number = Date.now()): string {
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return "";
  const secs = Math.round((t - now) / 1000);
  const abs = Math.abs(secs);
  const rtf = new Intl.RelativeTimeFormat(["en", "te", "hi", "kn"].includes(lang) ? lang : "en", { numeric: "auto" });
  if (abs < 60) return rtf.format(0, "second");
  if (abs < 3600) return rtf.format(Math.trunc(secs / 60), "minute");
  if (abs < 86400) return rtf.format(Math.trunc(secs / 3600), "hour");
  return rtf.format(Math.trunc(secs / 86400), "day");
}
