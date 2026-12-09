/**
 * "When the assistant is away" (C1's docs/contracts/away-reply.md, `GET/PUT /v1/tenants/{id}/ai-assistant/away-reply`): when a customer writes on WhatsApp and nobody answers, the assistant sends ONE short
 * message of the Owner's own words, once per customer in 12 hours, never with a price. The screen has one switch and one box per language. A box left empty uses the built-in sentence (`defaults`), which
 * the box shows as its placeholder. Anything the API sends beyond this is ignored.
 */
export const AWAY_LANGS = ["te", "en", "hi", "kn"] as const;
export type AwayLang = (typeof AWAY_LANGS)[number];
export const AWAY_MAX = 500;
export type AwayReply = {
  enabled: boolean;
  /** the Owner's own text per language; a language without one is absent */
  texts: Partial<Record<AwayLang, string>>;
  /** the built-in sentence per language, shown when a box is empty */
  defaults: Record<AwayLang, string>;
  changedAt: string | null;
  sentToday: number;
  dailyLimit: number;
};
export type AwayReplyError = "mfa" | "forbidden" | "not_available" | "invalid" | "down";

const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? Math.min(Math.trunc(v), 1_000_000) : 0);
const text = (v: unknown): string | null => (typeof v === "string" && v.trim() !== "" ? v.slice(0, AWAY_MAX) : null);

export function parseAwayReply(json: unknown): AwayReply | null {
  if (typeof json !== "object" || json === null || Array.isArray(json)) return null;
  const j = json as Record<string, unknown>;
  if (typeof j.enabled !== "boolean") return null;
  const own = typeof j.texts === "object" && j.texts !== null && !Array.isArray(j.texts) ? (j.texts as Record<string, unknown>) : {};
  const std = typeof j.defaults === "object" && j.defaults !== null && !Array.isArray(j.defaults) ? (j.defaults as Record<string, unknown>) : {};
  const texts: AwayReply["texts"] = {};
  const defaults = { te: "", en: "", hi: "", kn: "" } as Record<AwayLang, string>;
  for (const l of AWAY_LANGS) {
    const t = text(own[l]);
    if (t !== null) texts[l] = t;
    defaults[l] = text(std[l]) ?? "";
  }
  return { enabled: j.enabled, texts, defaults, changedAt: typeof j.changed_at === "string" ? j.changed_at.slice(0, 40) : null, sentToday: num(j.sent_today), dailyLimit: num(j.daily_limit) };
}

/** What the screen sends: the switch and the words of the languages that have some (an empty box is left out, so the built-in sentence applies). */
export type AwayInput = { enabled: boolean; texts: Partial<Record<AwayLang, string>> };
export function cleanInput(v: unknown): AwayInput | null {
  if (typeof v !== "object" || v === null) return null;
  const { enabled, texts } = v as { enabled?: unknown; texts?: unknown };
  if (typeof enabled !== "boolean" || typeof texts !== "object" || texts === null || Array.isArray(texts)) return null;
  const out: AwayInput["texts"] = {};
  for (const l of AWAY_LANGS) {
    const t = (texts as Record<string, unknown>)[l];
    if (t === undefined || t === null) continue;
    if (typeof t !== "string") return null;
    const s = t.trim();
    if (s.length > AWAY_MAX) return null;
    if (s !== "") out[l] = s;
  }
  return { enabled, texts: out };
}
