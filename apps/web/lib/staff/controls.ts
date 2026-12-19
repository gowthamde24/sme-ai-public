import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, iso, list, optInt, rec, str, uuid, word } from "@/lib/api/shape";

import type { PauseKind } from "./pausable";

/**
 * The buttons for what was terminal-only (work order console-by-morning-13dec.md item 2; C1's docs/contracts/admin-console-plus.md, switch ADMIN_ACTIONS, off = 404 = "Not switched on yet"). Every action carries a reason (always
 * typed words), is an audit row, and the dangerous ones a typed confirmation. No authenticator code per action (asked at sign-in only, owner 14 Dec 2026). SERVER-SAFE except the `api*` calls.
 */
export type Limits = { callMinutes: number | null; lines: number | null; leadFinderPerMonth: number | null };
export type Controls = {
  tenantId: string;
  name: string;
  demo: boolean;
  billingExempt: boolean;
  /** the business's own numbers (null = the plan's) */
  limits: Limits;
  /** what applies now (null = no limit); call minutes are a month's */
  effective: Limits;
  numberRentPlatformOn: boolean;
  archived: boolean;
  archivedAt: string | null;
  realDataOn: boolean;
  people: { userId: string; name: string; role: string; emailMasked: string; twoStepOn: boolean }[];
};
export type StaffMember = { staffId: string; name: string; role: string; emailMasked: string; twoStepOn: boolean; active: boolean; lastSeenAt: string | null };

const limitsOf = (v: unknown, what: string): Limits => {
  const l = rec(v, what);
  return { callMinutes: optInt(l.call_minutes, `${what}.call_minutes`), lines: optInt(l.lines, `${what}.lines`), leadFinderPerMonth: optInt(l.lead_finder_per_month, `${what}.lead_finder_per_month`) };
};

/** `{controls, people}` (GET) or a bare `controls` (an action's answer: people then empty). */
export function parseControls(raw: unknown): Controls {
  const top = rec(raw, "controls answer");
  const o = top.controls === undefined ? top : rec(top.controls, "controls");
  return {
    tenantId: uuid(o.tenant_id, "tenant_id"),
    name: str(o.name, "name", 200),
    demo: bool(o.demo, "demo"),
    billingExempt: bool(o.billing_exempt, "billing_exempt"),
    limits: limitsOf(o.limits, "limits"),
    effective: limitsOf(o.effective, "effective"),
    numberRentPlatformOn: bool(o.number_rent_platform_on, "number_rent_platform_on"),
    archived: bool(o.archived, "archived"),
    archivedAt: o.archived_at === null || o.archived_at === undefined ? null : iso(o.archived_at, "archived_at"),
    realDataOn: bool(o.real_data_on, "real_data_on"),
    people: (top.people === undefined || top.people === null ? [] : list(top.people, "people", 50)).map((x0) => {
      const x = rec(x0, "person");
      return { userId: uuid(x.user_id, "person.user_id"), name: str(x.name, "person.name", 200), role: word(x.role, "person.role", 30), emailMasked: x.email_masked === undefined || x.email_masked === null ? "" : str(x.email_masked, "person.email_masked", 200), twoStepOn: bool(x.two_step_on, "person.two_step_on") };
    }),
  };
}

export function parseStaff(raw: unknown): StaffMember[] {
  const o = rec(raw, "staff");
  return list(o.items, "staff.items", 200).map((r) => {
    const x = rec(r, "staff member");
    return {
      staffId: uuid(x.staff_id, "staff_id"),
      name: str(x.name, "name", 200),
      role: word(x.role, "role", 20),
      emailMasked: x.email_masked === undefined || x.email_masked === null ? "" : str(x.email_masked, "email_masked", 200),
      twoStepOn: bool(x.two_step_on, "two_step_on"),
      active: bool(x.active, "active"),
      lastSeenAt: x.last_seen_at === null || x.last_seen_at === undefined ? null : iso(x.last_seen_at, "last_seen_at"),
    };
  });
}

// ---- the requests (checked in the action, again by the API) ----
export type Reason = { code: string; text: string; confirm?: string };
export const EARLY_STATUSES = ["new", "reached", "set_up", "closed"] as const;
export type EarlyStatus = (typeof EARLY_STATUSES)[number];
export const INVITE_ROLES = ["support", "finance", "viewer"] as const;
export type RealDataRefs = { erasure: string; hosting: string; dpdpReview: string; restoreDrill: string };
/** A reference to a decision record, like `adr:0014` (C1). */
/** The do-not-call add's phone as the API takes it (DoNotCallIn: `^\+?[0-9 ()-]{6,20}$`); the API checks the digits again. */
export const DNC_PHONE = /^\+?[0-9 ()-]{6,20}$/;
export const REF = /^[a-z]{2,10}:[A-Za-z0-9._-]{1,40}$/;
/** C1's PR-9 profile fix: the GSTIN shape (the database checks it again with app.gstin_is_valid), the GST state code (BillingIn), an Indian PIN */
export const GSTIN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
export const STATE_CODE = /^(0[1-9]|[12][0-9]|3[0-8]|97|99)$/;
export const PIN = /^[1-9][0-9]{5}$/;
export type BillingFix = { legal_name: string; address: string; city: string; state_code: string; pin: string };
/** Only what the staff member typed: a blank box is never sent, so a correction can never clear a value by accident (C1's API would take null as "clear"). */
export type ProfilePatch = { name?: string; city?: string; gstin?: string; billing?: BillingFix };

export type ControlRequest =
  | { kind: "billing_exempt"; tenantId: string; exempt: boolean }
  | { kind: "limits"; tenantId: string; limits: Limits }
  | { kind: "archive" | "restore"; tenantId: string }
  | { kind: "real_data"; tenantId: string; on: boolean; refs?: RealDataRefs }
  | { kind: "reset_two_step"; tenantId: string; userId: string }
  | { kind: "early_delete"; id: string }
  | { kind: "early_status"; id: string; status: EarlyStatus }
  | { kind: "staff_invite"; email: string; name: string; role: (typeof INVITE_ROLES)[number] }
  | { kind: "staff_remove"; staffId: string }
  | { kind: "number_rent"; on: boolean }
  /** the number picker for the whole platform and its daily cap (C1's PR-2: was SQL only); confirm PICKER */
  | { kind: "picker"; enabled: boolean; dailyCap: number }
  /** ALL WhatsApp sending (C1's PR-2: was SQL only); confirm WHATSAPP-OFF to stop, WHATSAPP-ON to start again */
  | { kind: "outbox"; enabled: boolean }
  /** the number tools (C1's #1574 + PR-5): by row id; ready = the staff Owner and READY, the others owner and support */
  | { kind: "number_state"; tenantId: string; id: string; state: "needs_team" | "retry" | "ready" }
  | { kind: "number_renewal"; tenantId: string; id: string; renew: boolean }
  | { kind: "kyc_reset"; tenantId: string; to: "in_progress" | "created" }
  /** add one number to a business's do-not-call list after a complaint to us (C1's #1576): owner or support, confirm DO-NOT-CALL, add only (staff never remove); the shop sees the entry */
  | { kind: "dnc_add"; tenantId: string; phone: string }
  /** P1 "stop and revoke" (C1's PR-7, docs/contracts/admin-console-plus.md): end a live call (owner, support; never listens or takes over), sign a member out on every device (owner, support; their two-step stays), stop a member's calendar link (owner, REVOKE). The shop sees each in its activity. */
  | { kind: "call_hangup"; tenantId: string; callId: string }
  | { kind: "sessions_end"; tenantId: string; userId: string }
  | { kind: "calendar_revoke"; tenantId: string; userId: string }
  /** revoke one of the business's API keys (C1's PR-7): the staff Owner, REVOKE */
  | { kind: "key_revoke"; tenantId: string; keyId: string }
  /** P1 "account requests" (C1's PR-8, docs/contracts/admin-console-plus.md), each on the shop owner's own request and seen in the shop's activity: the plan stops at the end of the paid period (owner or finance, CANCEL; the payment provider is told as when the owner cancels; no refund), a deletion request is cancelled (owner; the business's name for a workspace request, CANCEL-DELETION for a member's own account), a member is removed (owner; their masked e-mail), the ownership moves after a verified dispute (owner; the business's name AND OWNER, a reason of 20 characters naming the verification) */
  | { kind: "plan_cancel"; tenantId: string }
  | { kind: "deletion_cancel"; tenantId: string; requestId: string }
  | { kind: "member_remove"; tenantId: string; userId: string }
  | { kind: "owner_change"; tenantId: string; newOwner: string; oldOwner: string; removeOld: boolean; confirmWord: string }
  /** pause what floods (C1's PR-6): owner or support, a reason; staff only pause, the shop switches it back on */
  | { kind: "staff_pause"; tenantId: string; what: PauseKind; id: string }
  /** correct the business's name, town, GSTIN or billing details on the owner's request (C1's PR-9): owner or support, a reason; the shop's activity names the fields, never the values */
  | { kind: "profile_fix"; tenantId: string; patch: ProfilePatch }
  /** the platform settings that were SQL in the terminal (C1's PR-10): the staff Owner, a reason, a typed word. The two billing switches are tools only: changing either is the owner's own typed decision */
  | { kind: "terms_gate"; enabled: boolean }
  | { kind: "billing_switch"; key: "billing_enforced" | "lapse_erasure"; enabled: boolean }
  | { kind: "plan_allowance"; plan: string; callMinutes: number; messages: number }
  /** change a staff member's role (C1's PR-11): the staff Owner, type their name; never the owner, never yourself; their console sessions end */
  | { kind: "staff_role"; staffId: string; role: (typeof INVITE_ROLES)[number] }
  /** give one of a business's numbers back at VoiceLink (C1's PR-12): the staff Owner, the number's last 4 digits, a reason of 20 characters; RELEASE-ACTIVE only for a line used in the last 14 days. The line closes and the rent stops (no refund) */
  | { kind: "number_release"; tenantId: string; id: string; forceWord: string | null }
  /** tell one waiting business that mobile numbers are back (C1's PR-12): owner or support, a reason; a DRY RUN unless the API's STAFF_STOCK_TELL_SEND is on (the owner's line) */
  | { kind: "stock_tell"; tenantId: string }
  /** correct the business type (C1's P2-B #1621): owner or support, the screen id ("other" = the generic pack), type PACK; the shop's own refusals apply */
  | { kind: "pack_fix"; tenantId: string; pack: string }
  /** the plan new businesses start on (C1's P2-C #1623): the staff Owner, one of the plans offered, type PLAN; it never changes a price */
  | { kind: "signup_plan"; plan: string };

/** The patch as the API takes it, or null: at least one part, each within C1's limits; billing is all five, each filled. */
export function checkPatch(v: unknown): ProfilePatch | null {
  if (typeof v !== "object" || v === null) return null;
  const x = v as Record<string, unknown>;
  const text = (s: unknown, max: number) => typeof s === "string" && s.trim().length >= 1 && s.trim().length <= max;
  const out: ProfilePatch = {};
  for (const k of Object.keys(x)) if (!["name", "city", "gstin", "billing"].includes(k)) return null;
  if (x.name !== undefined) { if (!text(x.name, 120)) return null; out.name = (x.name as string).trim(); }
  if (x.city !== undefined) { if (!text(x.city, 80)) return null; out.city = (x.city as string).trim(); }
  if (x.gstin !== undefined) { if (typeof x.gstin !== "string" || !GSTIN.test(x.gstin.trim().toUpperCase())) return null; out.gstin = x.gstin.trim().toUpperCase(); }
  if (x.billing !== undefined) {
    const bl = x.billing as Record<string, unknown> | null;
    if (typeof bl !== "object" || bl === null || Object.keys(bl).length !== 5) return null;
    if (!text(bl.legal_name, 200) || !text(bl.address, 300) || !text(bl.city, 80) || typeof bl.state_code !== "string" || !STATE_CODE.test(bl.state_code) || typeof bl.pin !== "string" || !PIN.test(bl.pin.trim())) return null;
    out.billing = { legal_name: (bl.legal_name as string).trim(), address: (bl.address as string).trim(), city: (bl.city as string).trim(), state_code: bl.state_code, pin: bl.pin.trim() };
  }
  return Object.keys(out).length > 0 ? out : null;
}

/** What an action gives back for the page: the new controls, or nothing (the page re-reads); `note` = a sentence the done step shows (the stock tell says whether it really sent). */
export type ControlDone = { controls: Controls | null; note?: string };

/** The stock tell's answer in one plain sentence (C1: `{dry_run, would_tell, emails, sent}`). */
export function stockTellNote(raw: unknown): string {
  const o = typeof raw === "object" && raw !== null ? (raw as Record<string, unknown>) : {};
  const n = (v: unknown) => (typeof v === "number" && Number.isInteger(v) && v >= 0 ? v : 0);
  const emails = Array.isArray(o.emails) ? o.emails.filter((e): e is string => typeof e === "string" && e.length <= 200).slice(0, 10) : [];
  const to = emails.length > 0 ? ` (${emails.join(", ")})` : "";
  if (o.dry_run === true) return `Not sent: sending is switched off. It would write to ${n(o.would_tell)} address${n(o.would_tell) === 1 ? "" : "es"}${to}. The business stays waiting.`;
  return `Sent to ${n(o.sent)} address${n(o.sent) === 1 ? "" : "es"}${to}. The business is no longer waiting.`;
}

const enc = encodeURIComponent;
const body = (reason: Reason, extra: Record<string, unknown> = {}) => JSON.stringify({ reason_code: reason.code, reason_text: reason.text, ...(reason.confirm !== undefined ? { confirm: reason.confirm } : {}), ...extra });
const post = (token: string, path: string, b: string) => apiRequest(path, token, { method: "POST", body: b });

export async function apiControls(token: string, tenantId: string): Promise<Controls> {
  return parseControls(await apiRequest(`/v1/admin/businesses/${enc(tenantId)}/controls`, token));
}
export async function apiStaff(token: string): Promise<StaffMember[]> {
  return parseStaff(await apiRequest("/v1/admin/staff", token));
}

/** One door for every action; the answer is read only where it is the new controls. */
export async function apiControl(token: string, r: ControlRequest, reason: Reason): Promise<ControlDone> {
  const b = (t: string) => `/v1/admin/businesses/${enc(t)}`;
  const controls = (raw: unknown): ControlDone => ({ controls: raw && typeof raw === "object" && ("billing_exempt" in raw || "controls" in raw) ? parseControls(raw) : null });
  // the platform switch answers `{number_rent_platform_on}`; the page re-reads the controls
  switch (r.kind) {
    case "billing_exempt":
      return controls(await post(token, `${b(r.tenantId)}/billing-exempt`, body(reason, { exempt: r.exempt })));
    case "limits":
      return controls(await apiRequest(`${b(r.tenantId)}/limits`, token, { method: "PUT", body: body(reason, { call_minutes: r.limits.callMinutes, lines: r.limits.lines, lead_finder_per_month: r.limits.leadFinderPerMonth }) }));
    case "archive":
    case "restore":
      return controls(await post(token, `${b(r.tenantId)}/${r.kind}`, body(reason)));
    case "real_data":
      return controls(await post(token, `${b(r.tenantId)}/real-data`, body(reason, { on: r.on, ...(r.on && r.refs ? { erasure_ref: r.refs.erasure, hosting_ref: r.refs.hosting, dpdp_review_ref: r.refs.dpdpReview, restore_drill_ref: r.refs.restoreDrill } : {}) })));
    case "reset_two_step":
      await post(token, `${b(r.tenantId)}/people/${enc(r.userId)}/reset-two-step`, body(reason));
      return { controls: null };
    case "early_delete":
      await post(token, `/v1/admin/early-access-requests/${enc(r.id)}/delete`, body(reason));
      return { controls: null };
    case "early_status":
      // no reason for a status (C1's doc)
      await post(token, `/v1/admin/early-access-requests/${enc(r.id)}/status`, JSON.stringify({ status: r.status }));
      return { controls: null };
    case "staff_invite":
      await post(token, "/v1/admin/staff/invite", body(reason, { email: r.email, name: r.name, role: r.role }));
      return { controls: null };
    case "staff_remove":
      await post(token, `/v1/admin/staff/${enc(r.staffId)}/remove`, body(reason));
      return { controls: null };
    case "number_rent":
      await post(token, "/v1/admin/settings/number-rent", body(reason, { on: r.on }));
      return { controls: null };
    case "picker":
      await post(token, "/v1/admin/settings/picker", body(reason, { enabled: r.enabled, daily_cap: r.dailyCap }));
      return { controls: null };
    case "outbox":
      await post(token, "/v1/admin/settings/whatsapp-outbox", body(reason, { enabled: r.enabled }));
      return { controls: null };
    case "number_state":
      await post(token, `${b(r.tenantId)}/numbers/state`, body(reason, { id: r.id, state: r.state }));
      return { controls: null };
    case "number_renewal":
      await post(token, `${b(r.tenantId)}/numbers/renewal`, body(reason, { id: r.id, renew: r.renew }));
      return { controls: null };
    case "kyc_reset":
      await post(token, `${b(r.tenantId)}/verification/reset`, body(reason, { to: r.to }));
      return { controls: null };
    case "dnc_add":
      await post(token, `${b(r.tenantId)}/do-not-call`, body(reason, { phone: r.phone }));
      return { controls: null };
    case "call_hangup":
      await post(token, `${b(r.tenantId)}/calls/${enc(r.callId)}/hang-up`, body(reason));
      return { controls: null };
    case "sessions_end":
      await post(token, `${b(r.tenantId)}/people/${enc(r.userId)}/sign-out`, body(reason));
      return { controls: null };
    case "calendar_revoke":
      await post(token, `${b(r.tenantId)}/calendar-feed/${enc(r.userId)}/revoke`, body(reason));
      return { controls: null };
    case "key_revoke":
      await post(token, `${b(r.tenantId)}/developer/keys/${enc(r.keyId)}/revoke`, body(reason));
      return { controls: null };
    case "plan_cancel":
      await post(token, `${b(r.tenantId)}/plan/cancel`, body(reason));
      return { controls: null };
    case "deletion_cancel":
      await post(token, `${b(r.tenantId)}/deletion/${enc(r.requestId)}/cancel`, body(reason));
      return { controls: null };
    case "member_remove":
      await post(token, `${b(r.tenantId)}/people/${enc(r.userId)}/remove`, body(reason));
      return { controls: null };
    case "owner_change":
      // two confirmations of their own (C1's OwnerChangeIn): the business's name and the word OWNER
      await post(token, `${b(r.tenantId)}/owner`, JSON.stringify({ reason_code: reason.code, reason_text: reason.text, new_owner: r.newOwner, old_owner: r.oldOwner, remove_old: r.removeOld, confirm_name: reason.confirm ?? "", confirm_word: r.confirmWord }));
      return { controls: null };
    case "pack_fix":
      await post(token, `${b(r.tenantId)}/pack`, body(reason, { pack: r.pack }));
      return { controls: null };
    case "signup_plan":
      await post(token, "/v1/admin/platform/signup-plan", body(reason, { plan: r.plan }));
      return { controls: null };
    case "staff_pause":
      await post(token, `${b(r.tenantId)}/pause`, body(reason, { kind: r.what, id: r.id }));
      return { controls: null };
    case "profile_fix":
      await post(token, `${b(r.tenantId)}/profile`, body(reason, r.patch));
      return { controls: null };
    case "terms_gate":
      await post(token, "/v1/admin/settings/terms", body(reason, { enabled: r.enabled }));
      return { controls: null };
    case "billing_switch":
      await post(token, "/v1/admin/settings/billing-switch", body(reason, { key: r.key, enabled: r.enabled }));
      return { controls: null };
    case "plan_allowance":
      await post(token, "/v1/admin/settings/plan-allowance", body(reason, { plan: r.plan, call_minutes: r.callMinutes, messages: r.messages }));
      return { controls: null };
    case "staff_role":
      await post(token, `/v1/admin/staff/${enc(r.staffId)}/role`, body(reason, { role: r.role }));
      return { controls: null };
    case "stock_tell":
      return { controls: null, note: stockTellNote(await post(token, `${b(r.tenantId)}/numbers/stock-tell`, body(reason))) };
    case "number_release":
      await post(token, `${b(r.tenantId)}/numbers/release`, body(reason, { id: r.id, ...(r.forceWord ? { force_word: r.forceWord } : {}) }));
      return { controls: null };
  }
}

// ---- the made-up sample (mock) ----
export function sampleControlsJson(tenantId: string, name = "Sample business") {
  const n = Number.parseInt(tenantId.slice(-1), 16) || 0;
  const own = { call_minutes: n === 2 ? 600 : null, lines: null, lead_finder_per_month: null };
  return {
    controls: {
      tenant_id: tenantId,
      name,
      demo: false,
      billing_exempt: n === 3,
      limits: own,
      effective: { call_minutes: own.call_minutes ?? 1500, lines: 1, lead_finder_per_month: 200 },
      number_rent_platform_on: true,
      archived: false,
      archived_at: null,
      real_data_on: n === 1,
    },
    people: [
      { user_id: `5a5a5a5a-0000-4000-8000-00000000000${n % 10}`, name: "Shop owner", role: "owner", email_masked: "sh•••@gmail.com", two_step_on: true },
      { user_id: `6b6b6b6b-0000-4000-8000-00000000000${n % 10}`, name: "Counter staff", role: "staff", email_masked: "co•••@gmail.com", two_step_on: false },
    ],
  };
}
export const SAMPLE_STAFF_JSON = {
  items: [
    { staff_id: "00000000-0000-4000-8000-00000000a001", name: "Gowtham", role: "owner", email_masked: "go•••@gmail.com", two_step_on: true, active: true, last_seen_at: "2026-12-13T08:40:00Z" },
    { staff_id: "00000000-0000-4000-8000-00000000a002", name: "Anu S.", role: "support", email_masked: "an•••@stack19.com", two_step_on: true, active: true, last_seen_at: "2026-12-12T16:10:00Z" },
    { staff_id: "00000000-0000-4000-8000-00000000a003", name: "Ravi K.", role: "viewer", email_masked: "ra•••@stack19.com", two_step_on: false, active: true, last_seen_at: null },
  ],
};

/** The sample answers an action as the API would (role, reason, confirmation), without remembering it: a refresh shows the sample again. */
export function sampleControl(r: ControlRequest, reason: Reason, role: string, businessName: (id: string) => string | null): ControlDone {
  const refuse = (status: number, code: string): never => {
    throw new ApiRequestError(status, code, code);
  };
  if (r.kind !== "early_status" && reason.text.trim().length < (r.kind === "archive" || r.kind === "owner_change" || r.kind === "number_release" ? 20 : 3)) refuse(422, "reason_required");
  // owner and support: a status, the number set-up moves, the verification reset and a do-not-call add (C1's #1576); owner and finance: a renewal; everything else the owner alone (the database's own roles)
  const supportToo = r.kind === "early_status" || r.kind === "kyc_reset" || r.kind === "dnc_add" || r.kind === "call_hangup" || r.kind === "sessions_end" || r.kind === "staff_pause" || r.kind === "profile_fix" || r.kind === "pack_fix" || r.kind === "stock_tell" || (r.kind === "number_state" && r.state !== "ready");
  const financeToo = r.kind === "number_renewal" || r.kind === "plan_cancel";
  if (role === "viewer" || (role === "finance" && !financeToo) || (role === "support" && !supportToo)) refuse(403, "forbidden");
  const name = "tenantId" in r ? businessName(r.tenantId) : null;
  const need = (word: string) => (reason.confirm === word ? undefined : refuse(422, "confirm_mismatch"));
  if (r.kind === "billing_exempt" || r.kind === "archive" || (r.kind === "real_data" && r.on)) need(name ?? "");
  if (r.kind === "reset_two_step") need("RESET");
  if (r.kind === "early_delete") need("DELETE");
  if (r.kind === "number_rent") need("RENT");
  if (r.kind === "terms_gate") need("TERMS");
  if (r.kind === "pack_fix") need("PACK");
  if (r.kind === "signup_plan") need("PLAN");
  if (r.kind === "billing_switch") need(r.key.toUpperCase());
  if (r.kind === "plan_allowance") need("ALLOWANCE");
  if (r.kind === "plan_allowance" && !(Number.isInteger(r.callMinutes) && r.callMinutes >= 0 && r.callMinutes <= 100_000 && Number.isInteger(r.messages) && r.messages >= 0 && r.messages <= 1_000_000)) refuse(422, "validation_error");
  if (r.kind === "staff_role") {
    const who = SAMPLE_STAFF_JSON.items.find((x) => x.staff_id === r.staffId);
    if (who?.role === "owner") refuse(409, "last_owner");
    if (who?.role === r.role) refuse(409, "already");
    need(who?.name ?? "");
  }
  if (r.kind === "number_release" && r.forceWord !== null && r.forceWord !== "RELEASE-ACTIVE") refuse(422, "number_release_refused");
  if (r.kind === "picker") need("PICKER");
  if (r.kind === "outbox") need(r.enabled ? "WHATSAPP-ON" : "WHATSAPP-OFF");
  if (r.kind === "picker" && (!Number.isInteger(r.dailyCap) || r.dailyCap < 1 || r.dailyCap > 50)) refuse(422, "validation_error");
  if (r.kind === "number_state" && r.state === "ready") need("READY");
  if (r.kind === "number_renewal") need(r.renew ? "RENEW" : "STOP");
  if (r.kind === "dnc_add") need("DO-NOT-CALL");
  if (r.kind === "calendar_revoke" || r.kind === "key_revoke") need("REVOKE");
  if (r.kind === "plan_cancel") need("CANCEL");
  if (r.kind === "owner_change") {
    need(name ?? "");
    if (r.confirmWord !== "OWNER") refuse(422, "confirm_mismatch");
    if (r.newOwner === r.oldOwner) refuse(422, "validation_error");
  }
  if (r.kind === "dnc_add" && !DNC_PHONE.test(r.phone)) refuse(422, "phone_invalid");
  if (r.kind === "profile_fix" && checkPatch(r.patch) === null) refuse(422, "validation_error");
  if (r.kind === "real_data" && r.on && (!r.refs || !Object.values(r.refs).every((v) => REF.test(v)))) refuse(422, "validation_error");
  if (r.kind === "stock_tell") return { controls: null, note: stockTellNote({ dry_run: true, would_tell: 1, emails: ["s***@gmail.com"], sent: 0 }) };
  if (!("tenantId" in r)) return { controls: null };
  const now = parseControls(sampleControlsJson(r.tenantId, name ?? "Sample business"));
  if (r.kind === "billing_exempt") return { controls: { ...now, billingExempt: r.exempt } };
  if (r.kind === "limits") return { controls: { ...now, limits: r.limits, effective: { callMinutes: r.limits.callMinutes ?? 1500, lines: r.limits.lines ?? 1, leadFinderPerMonth: r.limits.leadFinderPerMonth ?? 200 } } };
  if (r.kind === "archive") return { controls: { ...now, archived: true, archivedAt: new Date().toISOString() } };
  if (r.kind === "restore") return { controls: { ...now, archived: false, archivedAt: null } };
  if (r.kind === "real_data") return { controls: { ...now, realDataOn: r.on } };
  return { controls: null };
}
