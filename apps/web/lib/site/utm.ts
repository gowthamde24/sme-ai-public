/**
 * Where a visitor came from (planner work order 14 Dec 2026, item 3: reels and ads). The five `utm_*` tags of the address the visitor arrived on, read from the address itself when the form is sent: nothing is kept on the
 * device (no cookie, no storage), so no consent question arises. Small and pure: the waitlist form (a client island) imports it.
 */
export const UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"] as const;
export type UtmKey = (typeof UTM_KEYS)[number];
export type Utm = Partial<Record<UtmKey, string>>;

/** One tag's value: letters, digits and . _ - + only (a tag is a label, never free text), at most 60 characters; anything else is dropped. */
const clean = (v: unknown): string | null => {
  if (typeof v !== "string") return null;
  const s = v.trim().toLowerCase().replace(/\s+/g, "_").slice(0, 60);
  return /^[a-z0-9._+-]{1,60}$/.test(s) ? s : null;
};

/** The tags of an address's query (`?utm_source=ig&utm_medium=reel`), or of an object the browser sent; null when there is none. */
export function readUtm(from: URLSearchParams | Record<string, unknown> | null | undefined): Utm | null {
  if (!from) return null;
  const get = (k: string): unknown => (from instanceof URLSearchParams ? from.get(k) : from[k]);
  const out: Utm = {};
  for (const k of UTM_KEYS) {
    const v = clean(get(k));
    if (v) out[k] = v;
  }
  return Object.keys(out).length > 0 ? out : null;
}

/** The one line the staff console shows as a sign-up's source: "ig / reel / diwali" (source, medium, campaign), at most 60 characters. */
export function sourceLine(utm: Utm | null): string | null {
  if (!utm) return null;
  const parts = [utm.utm_source, utm.utm_medium, utm.utm_campaign].filter((x): x is string => !!x);
  return parts.length > 0 ? parts.join(" / ").slice(0, 60) : null;
}

/** The tags as a query string to carry them to the next page ("utm_source=ig&utm_medium=reel"), or "". */
export function utmQuery(utm: Utm | null): string {
  if (!utm) return "";
  return UTM_KEYS.filter((k) => utm[k]).map((k) => `${k}=${encodeURIComponent(utm[k]!)}`).join("&");
}
