import { ApiAuthError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * "Make it better" (C1's docs/contracts/enhance.md, 21 Nov 2026): `POST /v1/tenants/{t}/ai-assistant/enhance {language, text 3..1500}` (Owner, Admin; nothing is saved or sent). The answer is the rewrite, the real edits (each with the rule it followed) and
 * whether it was applied: `applied:false` leaves the text as it was and says why in one closed word. The numbers, amounts and dates stay exactly as typed, no link or promise is added and the language does not change (checked in code by the API).
 * SERVER ONLY, the signed-in person's own token. The text is the business's own words: never logged.
 */
export const ENHANCE_LANGS = ["en", "te", "hi", "kn", "ta", "ml", "mr"] as const;
export type EnhanceLang = (typeof ENHANCE_LANGS)[number];
export const ENHANCE_TEXT = { min: 3, max: 1500 } as const;
export const NOT_APPLIED = ["nothing_to_change", "unreadable", "numbers_changed", "link_added", "promise_added", "language_changed", "no_model"] as const;
export type NotApplied = (typeof NOT_APPLIED)[number];
export type EnhanceResult = { text: string; applied: boolean; reason: NotApplied | null; changes: { from: string; to: string; rule: string }[] };
export type EnhanceReply = { ok: true; result: EnhanceResult } | { ok: false; error: "busy" | "unavailable" | "forbidden" | "invalid" | "down" };

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
export function parseEnhance(json: unknown): EnhanceResult | null {
  if (!isRec(json) || typeof json.text !== "string" || json.text.length > 3000 || typeof json.applied !== "boolean") return null;
  const changes = Array.isArray(json.changes)
    ? json.changes.slice(0, 50).flatMap((c) => (isRec(c) && typeof c.from === "string" && typeof c.to === "string" && typeof c.rule === "string" && /^[a-z_]{1,30}$/.test(c.rule) && c.from.length <= 400 && c.to.length <= 400 ? [{ from: c.from, to: c.to, rule: c.rule }] : []))
    : [];
  const reason = (NOT_APPLIED as readonly unknown[]).includes(json.reason) ? (json.reason as NotApplied) : null;
  return { text: json.text, applied: json.applied, reason: json.applied ? null : (reason ?? "nothing_to_change"), changes: json.applied ? changes : [] };
}
export async function enhanceText(token: string, tenantId: string, language: string, text: string): Promise<EnhanceReply> {
  const body = text.trim();
  if (!isCanonicalUuid(tenantId) || !(ENHANCE_LANGS as readonly string[]).includes(language) || body.length < ENHANCE_TEXT.min || body.length > ENHANCE_TEXT.max) return { ok: false, error: "invalid" };
  try {
    const result = parseEnhance(await apiRequest(`/v1/tenants/${tenantId}/ai-assistant/enhance`, token, { method: "POST", body: JSON.stringify({ language, text: body }) }));
    return result ? { ok: true, result } : { ok: false, error: "down" };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof ApiRequestError) {
      const word = error.reason ?? error.code;
      if (word === "enhance_busy" || error.status === 429) return { ok: false, error: "busy" };
      if (word === "enhance_unavailable" || error.status === 503) return { ok: false, error: "unavailable" };
      if (error.status === 403 || error.status === 404) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "down" };
  }
}
