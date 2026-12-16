import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { list, optStr, rec, str } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * Staff console, "Notices" (owner, 15 Dec 2026; C1's contract, Release C): a short notice at the top of the app and the sign-in pages. `GET /v1/admin/notices`, `POST /v1/admin/notices`
 * {kind, audience, tenant_ids?, starts_at, ends_at, text:{en, te?, hi?, kn?}, reason_text?}, `POST /v1/admin/notices/{id}/end` (cannot be undone). Owner and support; every write is in the
 * staff log. Times are typed in India time (IST) and sent with +05:30. No delete: "End now" ends it. SERVER ONLY.
 */
export const NOTICE_KINDS = ["info", "maintenance", "incident"] as const;
export type NoticeKind = (typeof NOTICE_KINDS)[number];
export const KIND_LABEL: Record<NoticeKind, string> = { info: "Information", maintenance: "Planned maintenance", incident: "Service problem" };
export type NoticeTexts = { en: string; te?: string; hi?: string; kn?: string };
export type StaffNotice = { id: string; kind: NoticeKind; audience: "all" | "selected"; tenantIds: string[]; startsAt: string; endsAt: string; state: "scheduled" | "live" | "ended"; text: NoticeTexts; createdAt: string };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const oneOf = <T extends string>(v: unknown, all: readonly T[], what: string): T => {
  if (typeof v === "string" && (all as readonly string[]).includes(v)) return v as T;
  throw new Error(`Unexpected ${what} in a staff console response.`);
};
const texts = (v: unknown): NoticeTexts => {
  const x = rec(v, "text");
  const out: NoticeTexts = { en: str(x.en, "text.en", 300) };
  for (const l of ["te", "hi", "kn"] as const) {
    const t = optStr(x[l], `text.${l}`, 300);
    if (t) out[l] = t;
  }
  return out;
};

export function parseStaffNotices(raw: unknown): StaffNotice[] {
  return list(rec(raw, "notices").items, "notices", 500).map((r) => {
    const x = rec(r, "notice");
    const ids = Array.isArray(x.tenant_ids) ? x.tenant_ids.filter((t): t is string => typeof t === "string" && UUID.test(t)) : [];
    return {
      id: str(x.id, "id", 64),
      kind: oneOf(x.kind, NOTICE_KINDS, "kind"),
      audience: oneOf(x.audience, ["all", "selected"] as const, "audience"),
      tenantIds: ids,
      startsAt: str(x.starts_at, "starts_at", 40),
      endsAt: str(x.ends_at, "ends_at", 40),
      state: oneOf(x.state, ["scheduled", "live", "ended"] as const, "state"),
      text: texts(x.text),
      createdAt: str(x.created_at, "created_at", 40),
    };
  });
}

export const canSeeNotices = (role: StaffRole) => role === "owner" || role === "support";

export function sampleNoticesJson(now: number = Date.now()) {
  const iso = (ms: number) => new Date(ms).toISOString();
  return {
    items: [
      { id: "sample-live", kind: "maintenance", audience: "all", starts_at: iso(now - 3_600_000), ends_at: iso(now + 3_600_000), state: "live", text: { en: "Planned maintenance tonight from 23:00 to 23:30. Calls and messages may wait a few minutes." }, created_at: iso(now - 7_200_000) },
      { id: "sample-planned", kind: "info", audience: "selected", tenant_ids: ["00000000-0000-4000-8000-000000000002"], starts_at: iso(now + 86_400_000), ends_at: iso(now + 2 * 86_400_000), state: "scheduled", text: { en: "Your new phone number is ready to test." }, created_at: iso(now - 600_000) },
    ],
  };
}

export async function readStaffNotices(role: StaffRole): Promise<Result<StaffNotice[]>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseStaffNotices(await apiRequest("/v1/admin/notices", t)), "notices");
  }
  return attempt(async () => {
    if (!canSeeNotices(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseStaffNotices(sampleNoticesJson());
  }, "notices");
}

/** "2026-12-15T23:00" typed in India time -> an ISO time with +05:30; anything else is null. */
export function istToIso(v: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(v)) return null;
  const iso = `${v}:00+05:30`;
  return Number.isNaN(Date.parse(iso)) ? null : iso;
}
/** An ISO time shown in India time, the way the form types it ("2026-12-15T23:00"). */
export function isoToIst(iso: string): string {
  const d = new Date(Date.parse(iso) + 5.5 * 3_600_000);
  return d.toISOString().slice(0, 16);
}

export type NoticeDraft = { kind: NoticeKind; audience: "all" | "selected"; tenantIds: string[]; startsAt: string; endsAt: string; text: NoticeTexts; reason: string };
const MAX_MS = 30 * 86_400_000;

/** The form, checked as the API checks it again: a kind; everyone or 1 to 200 businesses (ids, one per line or comma); start and end in India time (end after start and in the future, at most 30 days); English 3 to 300 characters, the other languages optional; reason optional (3 to 300). */
export function readNoticeForm(form: FormData, now: number = Date.now()): { ok: true; draft: NoticeDraft } | { ok: false; why: string } {
  const kind = NOTICE_KINDS.find((k) => k === form.get("kind"));
  if (!kind) return { ok: false, why: "Choose what kind of notice this is." };
  const audience = form.get("audience") === "selected" ? "selected" : "all";
  const tenantIds = audience === "selected" ? [...new Set(String(form.get("businesses") ?? "").split(/[\s,]+/).filter(Boolean))] : [];
  if (audience === "selected" && (tenantIds.length < 1 || tenantIds.length > 200 || !tenantIds.every((t) => UUID.test(t)))) return { ok: false, why: "List 1 to 200 business ids, one per line." };
  const startsAt = istToIso(String(form.get("starts") ?? ""));
  const endsAt = istToIso(String(form.get("ends") ?? ""));
  if (!startsAt || !endsAt) return { ok: false, why: "Give a start and an end time." };
  const s = Date.parse(startsAt);
  const e = Date.parse(endsAt);
  if (e <= s) return { ok: false, why: "The end must be after the start." };
  if (e <= now) return { ok: false, why: "The end is already past." };
  if (e - s > MAX_MS) return { ok: false, why: "A notice can run for at most 30 days." };
  const en = String(form.get("text_en") ?? "").trim();
  if (en.length < 3 || en.length > 300) return { ok: false, why: "Write the English text: 3 to 300 characters." };
  const text: NoticeTexts = { en };
  for (const l of ["te", "hi", "kn"] as const) {
    const v = String(form.get(`text_${l}`) ?? "").trim();
    if (v.length > 300) return { ok: false, why: "Each text can be at most 300 characters." };
    if (v) text[l] = v;
  }
  const reason = String(form.get("reason") ?? "").trim();
  if (reason && (reason.length < 3 || reason.length > 300)) return { ok: false, why: "A reason, if given, is 3 to 300 characters." };
  return { ok: true, draft: { kind, audience, tenantIds, startsAt, endsAt, text, reason } };
}

export const NOTICE_OUTCOMES = ["created", "ended", "invalid", "not_allowed", "not_found", "failed", "signed_out"] as const;
export type NoticeOutcome = (typeof NOTICE_OUTCOMES)[number];
const outcomeOf = (error: unknown): NoticeOutcome => {
  if (error instanceof ApiRequestError) {
    if (error.status === 401) return "signed_out";
    if (error.status === 403) return "not_allowed";
    if (error.status === 404) return "not_found";
    if (error.status === 422) return "invalid";
  }
  return "failed";
};

export async function createNotice(role: StaffRole, d: NoticeDraft): Promise<NoticeOutcome> {
  if (!canSeeNotices(role)) return "not_allowed";
  if (staffConsole() !== "on") return "created"; // the made-up console: nothing is sent
  const t = (await requireUser()).accessToken;
  try {
    await apiRequest("/v1/admin/notices", t, { method: "POST", body: JSON.stringify({ kind: d.kind, audience: d.audience, ...(d.audience === "selected" ? { tenant_ids: d.tenantIds } : {}), starts_at: d.startsAt, ends_at: d.endsAt, text: d.text, ...(d.reason ? { reason_text: d.reason } : {}) }) });
    return "created";
  } catch (error) {
    return outcomeOf(error);
  }
}

export async function endNotice(role: StaffRole, id: string): Promise<NoticeOutcome> {
  if (!canSeeNotices(role)) return "not_allowed";
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(id)) return "invalid";
  if (staffConsole() !== "on") return "ended";
  const t = (await requireUser()).accessToken;
  try {
    await apiRequest(`/v1/admin/notices/${id}/end`, t, { method: "POST", body: "{}" });
    return "ended";
  } catch (error) {
    return outcomeOf(error);
  }
}
