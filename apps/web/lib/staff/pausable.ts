import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, isRec, optIso, optStr, uuid, word } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * "Pause what floods" (C1's P1 PR-6, #1598): what a business has that can flood it or its customers (a lead source, a Google Sheet, a CRM push, a webhook, a campaign, a calling list, a standing rule, a plan), each by id with
 * closed states only (never a name, label, address, secret or phone number). `GET /v1/admin/businesses/{t}/pausable?access_id=` (the 15-minute profile grant; owner and support), at most 50 of each kind, newest first.
 * Staff only PAUSE (owner or support, a reason); the shop switches it back on itself. A bad row is left out, never drawn wrong; a kind the API does not send is simply absent. SERVER-SAFE except the reader.
 */
export const PAUSE_KINDS = ["lead_source", "sheet_link", "crm_push", "webhook", "campaign", "outreach_batch", "outreach_rule", "task"] as const;
export type PauseKind = (typeof PAUSE_KINDS)[number];
export type PausableItem = {
  kind: PauseKind;
  id: string;
  /** the closed state word as sent ("active", "running", "paused" ...; on/off kinds read "on" or "off") */
  state: string;
  /** C1's rules: what staff may pause now */
  canPause: boolean;
  /** paused by our support (paused_reason / pause_reason "staff") */
  staffPaused: boolean;
  /** a closed type word where the kind has one (lead source kind, CRM type) */
  type: string | null;
  /** the latest sign of life or trouble: last lead received, last sync, failing since */
  lastAt: string | null;
  failing: boolean;
};
export type Pausable = Partial<Record<PauseKind, PausableItem[]>>;

const statusOf = (x: Record<string, unknown>, what: string): string => word(x.status, `${what}.status`, 40);
const onOff = (x: Record<string, unknown>, what: string): string => (bool(x.active, `${what}.active`) ? "on" : "off");

function item(kind: PauseKind, raw: unknown): PausableItem | null {
  if (!isRec(raw)) return null;
  const w = `pausable.${kind}`;
  try {
    const id = uuid(raw.id, `${w}.id`);
    const reason = optStr(raw.paused_reason ?? raw.pause_reason, `${w}.reason`, 40);
    const base = { kind, id, staffPaused: reason === "staff", type: null as string | null, lastAt: null as string | null, failing: false };
    switch (kind) {
      case "lead_source": {
        const state = statusOf(raw, w);
        return { ...base, state, canPause: state === "active", type: raw.kind === undefined || raw.kind === null ? null : word(raw.kind, `${w}.kind`, 40), lastAt: optIso(raw.last_received_at, `${w}.last_received_at`) };
      }
      case "sheet_link": {
        const state = statusOf(raw, w);
        return { ...base, state, canPause: state === "active", lastAt: optIso(raw.last_synced_at, `${w}.last_synced_at`), failing: raw.last_error !== null && raw.last_error !== undefined && raw.last_error !== "" };
      }
      case "crm_push":
      case "webhook": {
        const state = onOff(raw, w);
        const failingSince = optIso(raw.failing_since, `${w}.failing_since`);
        return { ...base, state, canPause: state === "on", type: kind === "crm_push" && typeof raw.type === "string" ? word(raw.type, `${w}.type`, 40) : null, lastAt: failingSince, failing: failingSince !== null };
      }
      case "campaign":
      case "task": {
        const state = statusOf(raw, w);
        return { ...base, state, canPause: state === "approved" || state === "running" };
      }
      case "outreach_batch": {
        const state = statusOf(raw, w);
        return { ...base, state, canPause: state === "running" };
      }
      case "outreach_rule": {
        const state = onOff(raw, w);
        return { ...base, state, canPause: state === "on" };
      }
    }
  } catch {
    return null;
  }
}

export function parsePausable(raw: unknown): Pausable {
  const top = isRec(raw) && isRec(raw.pausable) ? raw.pausable : raw;
  if (!isRec(top)) throw new ApiRequestError(502, "bad_answer", "Unexpected pausable in an API response.");
  const out: Pausable = {};
  for (const kind of PAUSE_KINDS) {
    const rows = top[kind];
    if (!Array.isArray(rows)) continue;
    out[kind] = rows.slice(0, 50).map((r) => item(kind, r)).filter((x): x is PausableItem => x !== null);
  }
  return out;
}

/** The staging sample: one plausible business (made up, ids only). */
export function samplePausableJson() {
  return {
    lead_source: [
      { id: "8a000000-0000-4000-8000-000000000001", kind: "website_form", status: "active", last_received_at: "2026-12-19T06:10:00Z" },
      { id: "8a000000-0000-4000-8000-000000000002", kind: "meta_lead_ads", status: "paused", last_received_at: null },
    ],
    sheet_link: [{ id: "8b000000-0000-4000-8000-000000000001", status: "active", last_synced_at: "2026-12-19T07:00:00Z", last_error: null }],
    webhook: [{ id: "8c000000-0000-4000-8000-000000000001", active: true, failing_since: "2026-12-18T22:00:00Z" }],
    outreach_batch: [{ id: "8d000000-0000-4000-8000-000000000001", status: "running", paused_reason: null }],
    outreach_rule: [{ id: "8e000000-0000-4000-8000-000000000001", active: false, paused_reason: "staff" }],
    task: [],
  };
}

export const canPause = (role: StaffRole) => role === "owner" || role === "support";

export async function readPausable(role: StaffRole, tenantId: string, access: string): Promise<Result<Pausable>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parsePausable(await apiRequest(`/v1/admin/businesses/${encodeURIComponent(tenantId)}/pausable?access_id=${encodeURIComponent(access)}`, t)), "pausable");
  }
  return attempt(async () => {
    if (!canPause(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    if (!access.startsWith("mock-access-")) throw new ApiRequestError(403, "access_required", "Open the business first.");
    return parsePausable(samplePausableJson());
  }, "pausable");
}
