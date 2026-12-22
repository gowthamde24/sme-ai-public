import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { dateTime, shortDate } from "./format";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * Every setting of one business, read-only (staff console P0 card 1, 18 Dec 2026; C1's #1572 `GET /v1/admin/businesses/{t}/settings?access_id=`): owner and support, under the 15-minute reason grant, one read row
 * per look. Closed words, counts, dates and masked values only (never a PAN, Aadhaar, token, key, message text, transcript or full phone number). The answer is turned into GROUPS of plain rows here: a group the
 * API did not send, or sent in a shape this screen does not know, is "Not known" on its own; it never hides the other groups. SERVER ONLY (the page draws the groups).
 */
export type SettingRow = { label: string; value: string };
export type SettingList = { title: string; empty: string; items: string[] };
export type SettingGroup = { key: string; title: string; rows: SettingRow[]; lists: SettingList[]; unknown?: boolean };

type Rec = Record<string, unknown>;
const isRec = (v: unknown): v is Rec => typeof v === "object" && v !== null && !Array.isArray(v);
const NOT_SET = "Not set";
const txt = (v: unknown, max = 120): string => (typeof v === "string" && v.trim() !== "" ? v.trim().slice(0, max) : typeof v === "number" && Number.isFinite(v) ? String(v) : NOT_SET);
const yes = (v: unknown): string => (v === true ? "Yes" : v === false ? "No" : NOT_SET);
const when = (v: unknown): string => (typeof v === "string" && v.length <= 40 && !Number.isNaN(Date.parse(v)) ? dateTime(v) : NOT_SET);
const day = (v: unknown): string => (typeof v === "string" && v.length <= 40 && !Number.isNaN(Date.parse(v)) ? shortDate(v) : NOT_SET);
const word = (v: unknown): string => (typeof v === "string" && /^[a-z0-9_.-]{1,60}$/i.test(v) ? v.replace(/_/g, " ") : NOT_SET);
const rupees = (paise: unknown): string => (typeof paise === "number" && Number.isInteger(paise) && paise >= 0 ? `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}` : NOT_SET);
const clock = (m: unknown): string => (typeof m === "number" && Number.isInteger(m) && m >= 0 && m <= 1440 ? `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}` : "");
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v.slice(0, 50) : []);
const words = (v: unknown): string => {
  const a = arr(v).filter((x): x is string => typeof x === "string").map((x) => x.replace(/_/g, " "));
  return a.length ? a.join(", ") : "None";
};
const line = (...parts: string[]): string => parts.filter((p) => p !== "" && p !== NOT_SET).join(" · ") || NOT_SET;

/** One group, built safely: anything unexpected makes this group "Not known", never the card. */
function group(key: string, title: string, raw: unknown, build: (o: Rec) => { rows?: SettingRow[]; lists?: SettingList[] }): SettingGroup {
  if (!isRec(raw)) return { key, title, rows: [], lists: [], unknown: true };
  try {
    const got = build(raw);
    return { key, title, rows: got.rows ?? [], lists: got.lists ?? [] };
  } catch {
    return { key, title, rows: [], lists: [], unknown: true };
  }
}
const list = (title: string, raw: unknown, each: (o: Rec) => string, empty = "None"): SettingList => ({ title, empty, items: arr(raw).filter(isRec).map(each) });

export function parseBusinessSettings(json: unknown): SettingGroup[] {
  const o: Rec = isRec(json) ? json : {};
  return [
    group("account", "Account and setup", o.account, (a) => {
      const setup: Rec = isRec(a.setup) ? a.setup : {};
      const policies: Rec = isRec(a.policies) ? a.policies : {};
      return {
        rows: [
          { label: "Owner's e-mail confirmed", value: yes(a.owner_email_confirmed) },
          { label: "Signed up", value: when(a.signed_up_at) },
          { label: "Signs in with", value: word(a.sign_in_provider) },
          { label: "Business name set", value: yes(setup.business_name) },
          { label: "Phone number", value: setup.phone_number_state !== undefined ? word(setup.phone_number_state) : yes(setup.phone_number) },
          { label: "Voice saved", value: yes(setup.voice_saved) },
          { label: "Rules saved", value: yes(setup.rules_saved) },
        ],
        lists: [{ title: "Policies accepted", empty: "None recorded", items: Object.entries(policies).filter(([, v]) => isRec(v)).map(([k, v]) => line(word(k), `version ${txt((v as Rec).version, 40)}`, day((v as Rec).accepted_at))) }],
      };
    }),
    group("privacy", "Privacy requests", o.privacy, (p) => ({
      lists: [
        list("Data exports open", p.exports_open, (e) => line(word(e.scope), word(e.status), `asked ${day(e.requested_at)}`)),
        list("Deletions open", p.deletions_open, (d) => line(word(d.kind), word(d.status), `due ${day(d.due_at)}`, d.blocked_reason ? `blocked: ${word(d.blocked_reason)}` : "")),
      ],
    })),
    group("assistant", "Assistant", o.assistant, (a) => ({
      rows: [
        { label: "Live", value: yes(a.live) },
        { label: "Paused by", value: a.paused_by === "support" ? "Stack19 support" : a.paused_by === "shop" ? "The shop" : "Not paused" },
        { label: "Last changed", value: when(a.changed_at) },
        { label: "Name", value: txt(a.name, 60) },
        { label: "Helpers on", value: yes(a.helpers_on) },
        { label: "Helpers switched off", value: words(a.helpers_switched_off) },
        { label: "Opening line languages", value: words(a.opening_line_languages) },
        { label: "Says it is an AI", value: yes(a.mentions_ai) },
      ],
    })),
    group("calling", "Calling", o.calling, (c) => ({
      rows: [
        { label: "Call days", value: words(c.days) },
        { label: "Call hours", value: clock(c.from_minute) && clock(c.to_minute) ? `${clock(c.from_minute)} to ${clock(c.to_minute)} (India time)` : NOT_SET },
        { label: "Main language", value: word(c.main_language) },
        { label: "The shop's daily call limit", value: txt(c.shop_daily_call_limit) },
        { label: "Platform daily cap", value: txt(c.platform_daily_cap) },
        { label: "All outgoing calls paused (platform)", value: yes(c.platform_paused) },
      ],
    })),
    group("whatsapp", "WhatsApp", o.whatsapp, (w) => {
      const acc = isRec(w.account) ? w.account : null;
      return {
        rows: [
          { label: "Auto-reply", value: yes(w.auto_reply) },
          { label: "Away reply", value: yes(w.away_reply) },
          { label: "Account", value: acc ? line(word(acc.status), txt(acc.display_phone, 32), acc.connected_at ? `connected ${day(acc.connected_at)}` : "", acc.disconnect_reason ? `disconnected: ${word(acc.disconnect_reason)}` : "") : "Not connected" },
        ],
        lists: [list("Templates (newest 50)", w.templates, (t) => line(txt(t.name, 80), word(t.language), word(t.category), word(t.status), t.reject_code ? `refused: ${word(t.reject_code)}` : ""))],
      };
    }),
    group("team", "Team", o.team, (t) => ({
      lists: [
        list("Members", t.members, (m) => line(word(m.role), txt(m.email, 80), m.two_step_on === true ? "two-step on" : "two-step off", m.last_sign_in_at ? `last sign-in ${day(m.last_sign_in_at)}` : "never signed in")),
        list("Invitations open", t.invitations_open, (i) => line(word(i.role), `sent ${day(i.created_at)}`, `ends ${day(i.expires_at)}`)),
      ],
    })),
    group("numbers", "Phone numbers", o.numbers, (n) => ({
      lists: [
        list("Numbers", n.items, (x) => line(`ending ${txt(x.last4, 4)}`, word(x.state), x.provider ? word(x.provider) : "", `bought ${day(x.bought_at)}`, x.activated_at ? `working since ${day(x.activated_at)}` : "", x.rent_status ? `rent ${word(x.rent_status)}` : "", x.paid_until ? `paid until ${day(x.paid_until)}` : "", x.price_paise !== undefined && x.price_paise !== null ? `${rupees(x.price_paise)} a month` : "")),
        list("Being set up", n.setting_up, (x) => line(`ending ${txt(x.last4, 4)}`, word(x.state), x.reason ? word(x.reason) : "", `tries ${txt(x.attempts, 6)}`, `started ${day(x.started_at)}`)),
        list("Calls at the same time (extra lines)", n.lines, (x) => line(word(x.status), x.channel_state ? word(x.channel_state) : "", `${rupees(x.price_paise)} a month`, x.paid_until ? `paid until ${day(x.paid_until)}` : "", x.ends_at_period_end === true ? "ends at period end" : "")),
      ],
    })),
    group("verification", "Business verification", o.verification === null ? {} : o.verification, (v) =>
      Object.keys(v).length === 0
        ? { rows: [{ label: "State", value: "Not started" }] }
        : {
            rows: [
              { label: "State", value: word(v.state) },
              { label: "Reason", value: v.reason ? word(v.reason) : "None" },
              { label: "Account type", value: word(v.account_type) },
              { label: "Last change", value: when(v.updated_at) },
              { label: "Uses another business's verification", value: yes(v.client_reused) },
            ],
          },
    ),
    group("billing", "Billing", o.billing, (b) => {
      const s = isRec(b.subscription) ? b.subscription : null;
      const cap = typeof b.ai_daily_cap_micros === "number" && b.ai_daily_cap_micros >= 0 ? `₹${(b.ai_daily_cap_micros / 1_000_000).toLocaleString("en-IN", { maximumFractionDigits: 2 })} a day` : NOT_SET;
      return {
        rows: [
          { label: "Plan", value: s ? line(word(s.plan_id), word(s.interval), word(s.status), s.next_charge_at ? `next charge ${day(s.next_charge_at)}` : "", s.ends_at_period_end === true ? "ends at period end" : "") : "Pay per use (no plan)" },
          { label: "Last payment failure", value: b.last_payment_failure_at ? when(b.last_payment_failure_at) : "None" },
          { label: "Free start used", value: b.free_start_used_at ? day(b.free_start_used_at) : "No" },
          { label: "AI spend cap", value: cap },
        ],
      };
    }),
    group("sources", "Where leads come from", o.sources, (s) => ({
      lists: [
        list("Lead sources", s.lead_sources, (x) => line(word(x.kind), word(x.status), `${txt(x.leads, 9)} leads`, x.last_lead_at ? `last lead ${day(x.last_lead_at)}` : "no lead yet")),
        list("Meta lead ads", s.meta_lead_ads, (x) => line(word(x.status), x.problem ? `problem: ${word(x.problem)}` : "", x.last_lead_at ? `last lead ${day(x.last_lead_at)}` : "")),
        list("Google Sheets", s.sheets, (x) => line(word(x.status), x.last_synced_at ? `synced ${day(x.last_synced_at)}` : "", x.last_error ? `last error: ${txt(x.last_error, 120)}` : "")),
      ],
    })),
  ];
}

/** The staging sample: one plausible business (made up; masked like the API). */
export function sampleBusinessSettingsJson(now: Date = new Date()) {
  const ago = (d: number) => new Date(now.getTime() - d * 86_400_000).toISOString();
  return {
    account: { owner_email_confirmed: true, signed_up_at: ago(12), sign_in_provider: "email", policies: { terms: { version: "2026-12-14", accepted_at: ago(12) }, privacy: { version: "2026-12-14", accepted_at: ago(12) } }, setup: { business_name: true, phone_number: true, phone_number_state: "ready", voice_saved: true, rules_saved: false } },
    privacy: { exports_open: [], deletions_open: [] },
    assistant: { live: true, paused_by: null, changed_at: ago(3), helpers_on: true, helpers_switched_off: ["follow_up"], name: "Priya", opening_line_languages: ["en", "te"], mentions_ai: true },
    calling: { days: ["mon", "tue", "wed", "thu", "fri", "sat"], from_minute: 600, to_minute: 1260, main_language: "te", shop_daily_call_limit: 20, platform_daily_cap: 20, platform_paused: false },
    whatsapp: { auto_reply: true, away_reply: false, account: { status: "connected", display_phone: "+91 98••• ••210", connected_at: ago(10), disconnect_reason: null }, templates: [{ name: "visit_reminder", language: "te", category: "utility", status: "approved", reject_code: null, checked_at: ago(2) }] },
    team: { members: [{ role: "owner", email: "sh•••@gmail.com", two_step_on: true, last_sign_in_at: ago(0) }], invitations_open: [] },
    numbers: {
      items: [{ id: "7a7a7a7a-0000-4000-8000-000000000001", last4: "2464", provider: "voicelink", inbound_on: true, bought_at: ago(9), state: "calls_on", activated_at: ago(8), rent_status: "active", paid_until: ago(-21), price_paise: 49900, renews: true }],
      setting_up: [{ id: "8b8b8b8b-0000-4000-8000-000000000001", last4: "7781", state: "mapped", reason: null, attempts: 2, started_at: ago(0) }],
      lines: [],
    },
    verification: { state: "verified", reason: null, account_type: "business", updated_at: ago(9), client_reused: false },
    billing: { subscription: null, last_payment_failure_at: null, free_start_used_at: ago(12), ai_daily_cap_micros: 50_000_000 },
    sources: { lead_sources: [{ kind: "website_form", status: "active", last_lead_at: ago(1), leads: 14 }], meta_lead_ads: [], sheets: [] },
  };
}

export const canSeeBusinessSettings = (role: StaffRole) => role === "owner" || role === "support";

/** The ONE read of a business's settings (raw answer): the Settings card and the number tools are both drawn from it, so a look writes one read row in the Audit log. */
export async function readSettingsJson(role: StaffRole, tenantId: string, access: string): Promise<Result<unknown>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => apiRequest(`/v1/admin/businesses/${encodeURIComponent(tenantId)}/settings?access_id=${encodeURIComponent(access)}`, t), "settings");
  }
  return attempt(async () => {
    if (!canSeeBusinessSettings(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    if (!access.startsWith("mock-access-")) throw new ApiRequestError(403, "access_required", "Open the business first.");
    return sampleBusinessSettingsJson();
  }, "settings");
}

export async function readBusinessSettings(role: StaffRole, tenantId: string, access: string): Promise<Result<SettingGroup[]>> {
  const got = await readSettingsJson(role, tenantId, access);
  return got.ok ? { ok: true, data: parseBusinessSettings(got.data) } : got;
}

// ---- "More about this business" (C1's P2-A #1622, `GET /v1/admin/businesses/{t}/more?access_id=`; owner and support, behind the profile grant; view only) ----
const n = (v: unknown): string => (typeof v === "number" && Number.isInteger(v) && v >= 0 ? v.toLocaleString("en-IN") : NOT_SET);
const counts = (v: unknown): string => {
  if (!isRec(v)) return NOT_SET;
  const parts = Object.entries(v).filter(([k, c]) => /^[a-z0-9_]{1,40}$/.test(k) && typeof c === "number" && Number.isInteger(c) && c > 0).map(([k, c]) => `${k.replace(/_/g, " ")} ${(c as number).toLocaleString("en-IN")}`);
  return parts.length ? parts.join(" · ") : "None";
};

/** The view-only extras, as groups of plain rows (a group the API did not send, or sent oddly, is "Not known" on its own). No e-mail, name or phone number is in the answer; a pronunciation word that looks like one comes as null. */
export function parseMore(json: unknown): SettingGroup[] {
  const o = isRec(json) ? json : {};
  return [
    group("voices", "Voices", o.voices, (v) => ({
      rows: [
        { label: "Voice", value: word(v.gender) },
        { label: "Languages", value: words(v.languages) },
      ],
      lists: [list("Per language", v.per_language, (x) => line(word(x.language), x.voice_id === null || x.voice_id === undefined ? "default voice" : `voice ${txt(x.voice_id, 40)}`, word(x.gender)))],
    })),
    group("pronunciations", "Pronunciations", o.pronunciations, (p) => ({
      rows: [{ label: "Words taught", value: n(p.count) }],
      lists: [list("Newest", p.items, (x) => line(typeof x.word === "string" && x.word.trim() !== "" ? txt(x.word, 60) : "(hidden)", x.language === null || x.language === undefined ? "all languages" : word(x.language), word(x.source), day(x.created_at)))],
    })),
    group("jobs", "Jobs and campaigns", o.jobs, (j) => {
      const r = isRec(j.outreach_rules) ? j.outreach_rules : {};
      return {
        rows: [
          { label: "Standing rules", value: line(`${n(r.active)} on`, `${n(r.paused)} paused`, isRec(r.paused_reasons) ? `why: ${counts(r.paused_reasons)}` : "") },
          { label: "Campaigns", value: counts(j.campaigns) },
          { label: "Offers", value: counts(j.offers) },
          { label: "Plans", value: counts(j.tasks) },
        ],
      };
    }),
    group("employees", "People on the team", { items: o.employees }, (e) => {
      const rows = (Array.isArray(e.items) ? e.items.slice(0, 200) : []).filter(isRec); // up to 200 (C1), so the count is right for a big team; the list below shows the first 50
      const byRole: Record<string, number> = {};
      for (const x of rows) if (typeof x.role === "string") byRole[x.role] = (byRole[x.role] ?? 0) + 1;
      return {
        rows: [{ label: "Members", value: `${rows.length} (${rows.filter((x) => x.active === true).length} active)` }, { label: "By role", value: counts(byRole) }],
        lists: [list("Joined", rows, (x) => line(word(x.role), x.active === false ? "inactive" : "", day(x.joined_at)))],
      };
    }),
    group("knowledge", "What the assistant knows", o.knowledge, (k) => ({
      rows: [
        { label: "Price rows", value: n(k.price_rows) },
        { label: "Catalogue items", value: n(k.catalogue_items) },
        { label: "What-you-sell list rows", value: n(k.sell_list_rows) },
        { label: "FAQ answers", value: n(k.faq_answers) },
        { label: "Note lines", value: n(k.notes_lines) },
      ],
    })),
    group("imports", "Imports (last 20)", { items: o.imports }, (i) => ({ lists: [list("Imports", i.items, (x) => line(word(x.kind), word(x.status), `${n(x.rows)} rows`, day(x.created_at)))] })),
    group("exports", "Data exports (last 20)", { items: o.exports }, (x0) => ({ lists: [list("Exports", x0.items, (x) => line(word(x.status), day(x.created_at)))] })),
    group("consent", "Marketing consent", o.marketing_consent, (c) => ({ rows: [{ label: "Granted", value: n(c.granted) }, { label: "Withdrawn", value: n(c.withdrawn) }, { label: "Not known", value: n(c.unknown) }] })),
    group("push", "Phone notifications", o.push, (p) => ({ rows: [{ label: "Devices", value: n(p.subscriptions) }, { label: "Last sent", value: when(p.last_at) }] })),
    group("takeover", "Live take-over", o.live_takeover, (t) => ({ rows: [{ label: "Owner may take over a live call", value: yes(t.enabled) }, { label: "Changed", value: when(t.updated_at) }] })),
  ];
}

export function sampleMoreJson(now: Date = new Date()) {
  const ago = (d: number) => new Date(now.getTime() - d * 86_400_000).toISOString();
  return {
    voices: { gender: "female", languages: ["te", "en"], per_language: [{ language: "te", voice_id: null, gender: "female" }, { language: "en", voice_id: "meera", gender: "female" }] },
    pronunciations: { count: 2, items: [{ id: "p1", created_at: ago(2), language: "te", source: "owner", word: "Kothapet" }, { id: "p2", created_at: ago(5), language: null, source: "suggested", word: null }] },
    jobs: { outreach_rules: { active: 1, paused: 1, paused_reasons: { owner: 1 } }, campaigns: { draft: 1, running: 1 }, offers: {}, tasks: { done: 3 } },
    employees: [{ user_id: "u1", role: "owner", joined_at: ago(12), active: true }, { user_id: "u2", role: "staff", joined_at: ago(4), active: true }],
    knowledge: { price_rows: 0, catalogue_items: 0, faq_answers: 6, notes_lines: 14, sell_list_rows: 24 },
    imports: [{ id: "i1", kind: "customers", status: "done", rows: 120, created_at: ago(9) }],
    exports: [],
    marketing_consent: { granted: 40, withdrawn: 2, unknown: 78 },
    push: { subscriptions: 1, last_at: ago(1) },
    live_takeover: { enabled: true, updated_at: ago(10) },
  };
}

export async function readMore(role: StaffRole, tenantId: string, access: string): Promise<Result<SettingGroup[]>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseMore(await apiRequest(`/v1/admin/businesses/${encodeURIComponent(tenantId)}/more?access_id=${encodeURIComponent(access)}`, t)), "more");
  }
  return attempt(async () => {
    if (!canSeeBusinessSettings(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    if (!access.startsWith("mock-access-")) throw new ApiRequestError(403, "access_required", "Open the business first.");
    return parseMore(sampleMoreJson());
  }, "more");
}
