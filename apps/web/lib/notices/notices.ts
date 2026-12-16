import { apiPublicRequest, apiRequest } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import type { Lang } from "@/i18n/lang";
import { noticesScreens } from "@/lib/screens/flag";

/**
 * The notice board (owner, 15 Dec 2026; C1's contract, Release C): a short notice from us at the top of the app and of the sign-in pages: `info`, planned `maintenance` or an
 * `incident`. `GET /v1/public/notices` (no sign-in, audience "all", live only, kept 15 seconds) and `GET /v1/tenants/{t}/notices` (any member; also the ones addressed to that
 * workspace) -> `{items:[{id, kind, text:{en, te?, hi?, kn?}, ends_at}]}`. Plain text only. Ordered incident, maintenance, info (the API's order is kept inside a kind).
 * NOTICES_SCREENS: unset = nothing is asked, `mock` = one sample notice (staging), `1` = the API. A read that fails is no notice, never an error on the page. SERVER ONLY.
 */
export const NOTICE_KINDS = ["incident", "maintenance", "info"] as const;
export type NoticeKind = (typeof NOTICE_KINDS)[number];
export type Notice = { id: string; kind: NoticeKind; text: { en: string } & Partial<Record<Exclude<Lang, "en">, string>>; endsAt: string };

const MAX = 300;
const clean = (v: unknown): string | null => (typeof v === "string" && v.trim().length > 0 && v.length <= MAX ? v.trim() : null);

export function parseNotices(json: unknown, now: number = Date.now()): Notice[] {
  const items = typeof json === "object" && json !== null && Array.isArray((json as { items?: unknown }).items) ? ((json as { items: unknown[] }).items) : [];
  const out: Notice[] = [];
  for (const raw of items.slice(0, 20)) {
    if (typeof raw !== "object" || raw === null) continue;
    const r = raw as Record<string, unknown>;
    const kind = NOTICE_KINDS.find((k) => k === r.kind);
    const t = typeof r.text === "object" && r.text !== null ? (r.text as Record<string, unknown>) : {};
    const en = clean(t.en);
    const ends = typeof r.ends_at === "string" ? Date.parse(r.ends_at) : NaN;
    if (typeof r.id !== "string" || r.id.length === 0 || r.id.length > 64 || !kind || !en || Number.isNaN(ends) || ends <= now) continue;
    const text: Notice["text"] = { en };
    for (const l of ["te", "hi", "kn"] as const) {
      const v = clean(t[l]);
      if (v) text[l] = v;
    }
    out.push({ id: r.id, kind, text, endsAt: r.ends_at as string });
  }
  return out.sort((a, b) => NOTICE_KINDS.indexOf(a.kind) - NOTICE_KINDS.indexOf(b.kind));
}

/** The notice in the person's language, else English. */
export const noticeText = (n: Notice, lang: Lang): string => (lang === "en" ? n.text.en : (n.text[lang] ?? n.text.en));
/** An incident stays until it ends; the others can be hidden by the person. */
export const canHide = (kind: NoticeKind): boolean => kind !== "incident";

/** The staging sample (`mock`): one planned maintenance notice that always ends in an hour. */
export const sampleNotices = (now: number = Date.now()): Notice[] => [
  { id: "sample-maintenance", kind: "maintenance", text: { en: "Planned maintenance tonight from 23:00 to 23:30. Calls and messages may wait a few minutes." }, endsAt: new Date(now + 3_600_000).toISOString() },
];

const KEEP_MS = 15_000;
let lastPublic: { at: number; value: Notice[] } | null = null;

/** The notices of the sign-in pages (no sign-in). */
export async function readPublicNotices(now: number = Date.now()): Promise<Notice[]> {
  const mode = noticesScreens();
  if (mode === "off") return [];
  if (mode === "mock") return sampleNotices(now);
  if (lastPublic && now - lastPublic.at < KEEP_MS) return lastPublic.value.filter((n) => Date.parse(n.endsAt) > now);
  try {
    const value = parseNotices(await apiPublicRequest("/v1/public/notices"), now);
    lastPublic = { at: now, value };
    return value;
  } catch {
    return lastPublic?.value.filter((n) => Date.parse(n.endsAt) > now) ?? [];
  }
}

/** The notices of one workspace (the ones for everyone and the ones addressed to it). */
export async function readTenantNotices(accessToken: string, tenantId: string, now: number = Date.now()): Promise<Notice[]> {
  const mode = noticesScreens();
  if (mode === "off" || !isCanonicalUuid(tenantId)) return [];
  if (mode === "mock") return sampleNotices(now);
  try {
    return parseNotices(await apiRequest(`/v1/tenants/${tenantId}/notices`, accessToken), now);
  } catch {
    return [];
  }
}
