"use server";

import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";
import { type ControlDone, type ControlRequest, DNC_PHONE, EARLY_STATUSES, INVITE_ROLES, REF, apiControl, checkPatch, sampleControl } from "@/lib/staff/controls";
import { staffSource } from "@/lib/staff/load";
import { PAUSE_KINDS } from "@/lib/staff/pausable";
import { REASONS, wordsProblem } from "@/lib/staff/reasons";
import { type Failure, attempt } from "@/lib/staff/source";
import { businessById } from "@/lib/staff/staff-fixtures";

/**
 * The buttons of work order item 2 (13 Dec 2026) as ONE server action, so the browser talks only to this app and the API sees the signed-in person's own token. Every input is checked here again (the API checks it a third time):
 * the ids, the reason (a code from the list and ALWAYS typed words), the typed confirmation is passed as typed (the API compares it). A refusal comes back as a closed word, never as the API's message.
 * No authenticator code per action (asked at sign-in only, owner 14 Dec 2026).
 */
export type ControlOutcome = { ok: true; data: ControlDone } | { ok: false; failure: Failure };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EMAIL = /^[^\s@]{1,64}@[^\s@]{1,190}\.[A-Za-z]{2,24}$/;
const id = (v: unknown): v is string => typeof v === "string" && UUID.test(v);
const limit = (v: unknown, max: number): v is number | null => v === null || (typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= max);

/** The request as sent, or null when any part of it is not what the screen could have made. */
export async function checkRequest(r: unknown): Promise<ControlRequest | null> {
  if (typeof r !== "object" || r === null) return null;
  const x = r as Record<string, unknown>;
  switch (x.kind) {
    case "billing_exempt":
      return id(x.tenantId) && typeof x.exempt === "boolean" ? { kind: x.kind, tenantId: x.tenantId, exempt: x.exempt } : null;
    case "limits": {
      const l = (x.limits ?? {}) as Record<string, unknown>;
      return id(x.tenantId) && limit(l.callMinutes, 1_000_000) && limit(l.lines, 50) && limit(l.leadFinderPerMonth, 100_000) ? { kind: x.kind, tenantId: x.tenantId, limits: { callMinutes: l.callMinutes, lines: l.lines, leadFinderPerMonth: l.leadFinderPerMonth } } : null;
    }
    case "archive":
    case "restore":
      return id(x.tenantId) ? { kind: x.kind, tenantId: x.tenantId } : null;
    case "real_data": {
      if (!id(x.tenantId) || typeof x.on !== "boolean") return null;
      if (!x.on) return { kind: x.kind, tenantId: x.tenantId, on: false };
      const f = (x.refs ?? {}) as Record<string, unknown>;
      const refs = { erasure: f.erasure, hosting: f.hosting, dpdpReview: f.dpdpReview, restoreDrill: f.restoreDrill };
      return Object.values(refs).every((v) => typeof v === "string" && REF.test(v)) ? { kind: x.kind, tenantId: x.tenantId, on: true, refs: refs as Record<keyof typeof refs, string> } : null;
    }
    case "reset_two_step":
      return id(x.tenantId) && id(x.userId) ? { kind: x.kind, tenantId: x.tenantId, userId: x.userId } : null;
    case "early_delete":
      return id(x.id) ? { kind: x.kind, id: x.id } : null;
    case "early_status":
      return id(x.id) && EARLY_STATUSES.includes(x.status as never) ? { kind: x.kind, id: x.id, status: x.status as (typeof EARLY_STATUSES)[number] } : null;
    case "staff_invite":
      return typeof x.email === "string" && EMAIL.test(x.email.trim()) && typeof x.name === "string" && x.name.trim().length >= 1 && x.name.trim().length <= 100 && INVITE_ROLES.includes(x.role as never)
        ? { kind: x.kind, email: x.email.trim(), name: x.name.trim(), role: x.role as (typeof INVITE_ROLES)[number] }
        : null;
    case "staff_remove":
      return id(x.staffId) ? { kind: x.kind, staffId: x.staffId } : null;
    case "number_rent":
      return typeof x.on === "boolean" ? { kind: x.kind, on: x.on } : null;
    case "picker":
      return typeof x.enabled === "boolean" && typeof x.dailyCap === "number" && Number.isInteger(x.dailyCap) && x.dailyCap >= 1 && x.dailyCap <= 50 ? { kind: x.kind, enabled: x.enabled, dailyCap: x.dailyCap } : null;
    case "outbox":
      return typeof x.enabled === "boolean" ? { kind: x.kind, enabled: x.enabled } : null;
    case "number_state":
      return id(x.tenantId) && id(x.id) && (x.state === "needs_team" || x.state === "retry" || x.state === "ready") ? { kind: x.kind, tenantId: x.tenantId, id: x.id, state: x.state } : null;
    case "number_renewal":
      return id(x.tenantId) && id(x.id) && typeof x.renew === "boolean" ? { kind: x.kind, tenantId: x.tenantId, id: x.id, renew: x.renew } : null;
    case "kyc_reset":
      return id(x.tenantId) && (x.to === "in_progress" || x.to === "created") ? { kind: x.kind, tenantId: x.tenantId, to: x.to } : null;
    case "dnc_add":
      return id(x.tenantId) && typeof x.phone === "string" && DNC_PHONE.test(x.phone.trim()) ? { kind: x.kind, tenantId: x.tenantId, phone: x.phone.trim() } : null;
    case "call_hangup":
      return id(x.tenantId) && id(x.callId) ? { kind: x.kind, tenantId: x.tenantId, callId: x.callId } : null;
    case "key_revoke":
      return id(x.tenantId) && id(x.keyId) ? { kind: x.kind, tenantId: x.tenantId, keyId: x.keyId } : null;
    case "sessions_end":
    case "calendar_revoke":
      return id(x.tenantId) && id(x.userId) ? { kind: x.kind, tenantId: x.tenantId, userId: x.userId } : null;
    case "plan_cancel":
      return id(x.tenantId) ? { kind: x.kind, tenantId: x.tenantId } : null;
    case "deletion_cancel":
      return id(x.tenantId) && id(x.requestId) ? { kind: x.kind, tenantId: x.tenantId, requestId: x.requestId } : null;
    case "member_remove":
      return id(x.tenantId) && id(x.userId) ? { kind: x.kind, tenantId: x.tenantId, userId: x.userId } : null;
    case "owner_change":
      return id(x.tenantId) && id(x.newOwner) && id(x.oldOwner) && x.newOwner !== x.oldOwner && typeof x.removeOld === "boolean" && typeof x.confirmWord === "string" && x.confirmWord.length <= 20
        ? { kind: x.kind, tenantId: x.tenantId, newOwner: x.newOwner, oldOwner: x.oldOwner, removeOld: x.removeOld, confirmWord: x.confirmWord }
        : null;
    case "pack_fix":
      return id(x.tenantId) && typeof x.pack === "string" && /^[a-z][a-z0-9_]{1,30}$/.test(x.pack) ? { kind: x.kind, tenantId: x.tenantId, pack: x.pack } : null;
    case "signup_plan":
      return typeof x.plan === "string" && /^[a-z][a-z0-9_]{1,30}$/.test(x.plan) ? { kind: x.kind, plan: x.plan } : null;
    case "staff_pause":
      return id(x.tenantId) && id(x.id) && PAUSE_KINDS.includes(x.what as never) ? { kind: x.kind, tenantId: x.tenantId, what: x.what as (typeof PAUSE_KINDS)[number], id: x.id } : null;
    case "profile_fix": {
      const patch = checkPatch(x.patch);
      return id(x.tenantId) && patch ? { kind: x.kind, tenantId: x.tenantId, patch } : null;
    }
    case "terms_gate":
      return typeof x.enabled === "boolean" ? { kind: x.kind, enabled: x.enabled } : null;
    case "billing_switch":
      return (x.key === "billing_enforced" || x.key === "lapse_erasure") && typeof x.enabled === "boolean" ? { kind: x.kind, key: x.key, enabled: x.enabled } : null;
    case "plan_allowance":
      return typeof x.plan === "string" && /^[a-z][a-z0-9_]{1,40}$/.test(x.plan) && limit(x.callMinutes, 100_000) && x.callMinutes !== null && limit(x.messages, 1_000_000) && x.messages !== null ? { kind: x.kind, plan: x.plan, callMinutes: x.callMinutes, messages: x.messages } : null;
    case "staff_role":
      return id(x.staffId) && INVITE_ROLES.includes(x.role as never) ? { kind: x.kind, staffId: x.staffId, role: x.role as (typeof INVITE_ROLES)[number] } : null;
    case "stock_tell":
      return id(x.tenantId) ? { kind: x.kind, tenantId: x.tenantId } : null;
    case "number_release":
      return id(x.tenantId) && id(x.id) && (x.forceWord === null || x.forceWord === undefined || (typeof x.forceWord === "string" && x.forceWord.length <= 20)) ? { kind: x.kind, tenantId: x.tenantId, id: x.id, forceWord: typeof x.forceWord === "string" && x.forceWord.trim() !== "" ? x.forceWord.trim() : null } : null;
    default:
      return null;
  }
}

export async function controlAction(request: unknown, reasonCode: string, reasonText: string, confirm: string | null): Promise<ControlOutcome> {
  const { mock, role } = await staffSource();
  const r = await checkRequest(request);
  if (!r) return { ok: false, failure: "invalid" };
  const text = typeof reasonText === "string" ? reasonText.trim().slice(0, 300) : "";
  // a status needs no reason (C1's doc); archiving needs 20 characters of words
  const reasoned = r.kind !== "early_status";
  if (reasoned && (typeof reasonCode !== "string" || !REASONS.some((x) => x.code === reasonCode) || wordsProblem(reasonCode, text) !== null || text.length < (r.kind === "archive" || r.kind === "owner_change" || r.kind === "number_release" ? 20 : 3))) return { ok: false, failure: "reason_required" };
  const reason = { code: reasoned ? reasonCode : "", text, ...(typeof confirm === "string" ? { confirm: confirm.slice(0, 200) } : {}) };
  if (mock || staffConsole() !== "on") {
    const got = await attempt(async () => sampleControl(r, reason, role, (t) => businessById(t)?.name ?? null), "controls");
    return got.ok ? { ok: true, data: got.data } : { ok: false, failure: got.failure };
  }
  const user = await requireUser();
  const got = await attempt(() => apiControl(user.accessToken, r, reason), "controls");
  return got.ok ? { ok: true, data: got.data } : { ok: false, failure: got.failure };
}
