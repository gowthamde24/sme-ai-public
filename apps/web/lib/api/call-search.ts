import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * Search the words said on calls (C1's docs/contracts/calls-search.md): `POST /v1/tenants/{t}/calls/search`, Owner and Admin only. A POST on purpose: what a person searches for is customer words and never sits in an address. Read-only.
 * The words are ALL required (AND), whole words or the start of a word, 2 to 80 letters, at most 6 words. SERVER ONLY, with the person's own token. Nothing here logs the words.
 */
export const SEARCH_WHO = ["any", "caller"] as const;
export const SEARCH_DIRECTION = ["any", "inbound", "outbound"] as const;
export type SearchWho = (typeof SEARCH_WHO)[number];
export type SearchDirection = (typeof SEARCH_DIRECTION)[number];
export const SEARCH_PAGE = 10;

export type SearchLine = { i: number; who: "caller" | "assistant"; text: string; textEn: string | null };
export type SearchHit = { callId: string; createdAt: string; direction: "inbound" | "outbound" | null; durationS: number | null; language: string | null; contactName: string | null; matches: SearchLine[]; moreMatches: number };
export type SearchPage = { items: SearchHit[]; hasMore: boolean; limited: boolean; nextOffset: number | null };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const text = (v: unknown, max: number): string | null => (typeof v === "string" && v.trim() !== "" ? v.slice(0, max) : null);
const bad = (): never => {
  throw new ApiContractError("Unexpected call search answer.");
};

/** The words as the API wants them: trimmed, white space made single. Returns the reason it cannot be sent (nothing is asked then), or the clean words. */
export function cleanQuery(raw: unknown): { ok: true; q: string } | { ok: false; error: "short" | "long" } {
  const q = typeof raw === "string" ? raw.trim().replace(/\s+/g, " ") : "";
  if ([...q].length < 2) return { ok: false, error: "short" };
  if ([...q].length > 80 || q.split(" ").length > 6) return { ok: false, error: "long" };
  return { ok: true, q };
}

export function parseSearch(json: unknown): SearchPage {
  if (!isRecord(json) || !Array.isArray(json.items) || typeof json.has_more !== "boolean") return bad();
  const items = json.items.slice(0, 25).map((raw): SearchHit => {
    if (!isRecord(raw) || typeof raw.call_id !== "string" || !isCanonicalUuid(raw.call_id) || typeof raw.created_at !== "string" || Number.isNaN(Date.parse(raw.created_at))) return bad();
    const matches = (Array.isArray(raw.matches) ? raw.matches : []).slice(0, 3).flatMap((m): SearchLine[] => {
      if (!isRecord(m) || typeof m.i !== "number" || !Number.isInteger(m.i) || m.i < 0 || (m.who !== "caller" && m.who !== "assistant")) return [];
      const line = text(m.text, 300);
      return line === null ? [] : [{ i: m.i, who: m.who, text: line, textEn: text(m.text_en, 300) }];
    });
    const more = typeof raw.more_matches === "number" && Number.isInteger(raw.more_matches) && raw.more_matches > 0 ? Math.min(raw.more_matches, 1_000_000) : 0;
    return {
      callId: raw.call_id,
      createdAt: raw.created_at,
      direction: raw.direction === "inbound" || raw.direction === "outbound" ? raw.direction : null,
      durationS: typeof raw.duration_s === "number" && Number.isFinite(raw.duration_s) && raw.duration_s >= 0 ? Math.round(raw.duration_s) : null,
      language: text(raw.language, 12),
      contactName: text(raw.contact_name, 80),
      matches,
      moreMatches: more,
    };
  });
  const next = typeof json.next_offset === "number" && Number.isInteger(json.next_offset) && json.next_offset > 0 && json.next_offset <= 500 ? json.next_offset : null;
  return { items, hasMore: json.has_more && next !== null, limited: json.limited === true, nextOffset: next };
}

export async function searchCalls(token: string, tenantId: string, input: { q: string; who: SearchWho; direction: SearchDirection; offset: number }): Promise<SearchPage> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  const body = JSON.stringify({ q: input.q, who: input.who, direction: input.direction, limit: SEARCH_PAGE, offset: input.offset });
  return parseSearch(await apiRequest(`/v1/tenants/${tenantId}/calls/search`, token, { method: "POST", body }));
}
