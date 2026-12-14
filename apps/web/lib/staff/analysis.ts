import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bad, bool, int, iso, list, optStr, rec, str, uuid, word } from "@/lib/api/shape";
import { SITE_PACKS } from "@/lib/site/packs";

/**
 * The owner's analysis pages of the staff console (work order console-by-morning-13dec.md item 3; C1's docs/contracts/admin-console-plus.md, switch ADMIN_ANALYSIS, off = 404): Sign-ups, Funnel, Usage and cost, Customer health, Support
 * numbers. Read only and numbers only: no phone number, e-mail address, message words or call audio is asked for or read (a stray field is never looked at). The readers name fields, never values. SERVER-SAFE except the `api*` calls.
 */
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const day = (v: unknown, what: string): string => (typeof v === "string" && DAY.test(v) ? v : bad(what));
const num = (v: unknown, what: string): number => (typeof v === "number" && Number.isFinite(v) ? v : bad(what));
const optNum = (v: unknown, what: string): number | null => (v === null || v === undefined ? null : num(v, what));
const arr = (v: unknown, what: string, max = 1000): unknown[] => (v === undefined || v === null ? [] : list(v, what, max));

export type Count = { key: string; count: number };
/** `free`: the key is a short line, not a closed word (a sign-up's source, "ig / reel / diwali": SIGNUP_SOURCE, planner 14 Dec 2026). */
const countsOf = (v: unknown, what: string, free = false): Count[] =>
  arr(v, what, 60).map((row) => {
    const x = rec(row, what);
    return { key: free ? str(x.key, `${what}.key`, 60) : word(x.key, `${what}.key`, 60), count: int(x.count, `${what}.count`) };
  });
const yesNo = (v: unknown, what: string): { yes: number; no: number; unknown: number } => {
  const x = rec(v, what);
  return { yes: int(x.yes, `${what}.yes`), no: int(x.no, `${what}.no`), unknown: x.unknown === undefined ? 0 : int(x.unknown, `${what}.unknown`) };
};

// ---- Sign-ups ----
export type SignupRow = { id: string; at: string; name: string | null; businessType: string; town: string; language: string; source: string | null; adTick: boolean; reached: boolean | null; setUp: boolean };
export type Signups = {
  from: string;
  to: string;
  total: number;
  days: { day: string; count: number }[];
  byLanguage: Count[];
  byBusinessType: Count[];
  bySource: Count[];
  adTick: { yes: number; no: number; unknown: number };
  reached: { yes: number; no: number; unknown: number };
  setUp: { yes: number; no: number; unknown: number };
  items: SignupRow[];
};
const reachedOf = (v: unknown): boolean | null => {
  if (v === null || v === undefined || v === "unknown") return null;
  if (v === "yes" || v === true) return true;
  if (v === "no" || v === false) return false;
  return bad("reached");
};

export function parseSignups(raw: unknown): Signups {
  const o = rec(raw, "signups");
  return {
    from: day(o.period_from, "period_from"),
    to: day(o.period_to, "period_to"),
    total: int(o.total, "total"),
    days: arr(o.days, "days", 400).map((d) => {
      const x = rec(d, "day");
      return { day: day(x.day, "day.day"), count: int(x.count, "day.count") };
    }),
    byLanguage: countsOf(o.by_language, "by_language"),
    byBusinessType: countsOf(o.by_business_type, "by_business_type"),
    bySource: countsOf(o.by_source, "by_source", true),
    adTick: yesNo(o.ad_tick, "ad_tick"),
    reached: yesNo(o.reached, "reached"),
    setUp: yesNo(o.set_up, "set_up"),
    items: arr(o.items, "items", 500).map((r) => {
      const x = rec(r, "signup");
      return {
        id: uuid(x.id, "id"),
        at: iso(x.created_at, "created_at"),
        // a viewer gets no names (C1, 13 Dec)
        name: optStr(x.name, "name", 200),
        businessType: word(x.business_type, "business_type", 40),
        town: x.city === undefined || x.city === null ? "" : str(x.city, "city", 200),
        language: word(x.language, "language", 8),
        source: x.source === undefined || x.source === null ? null : str(x.source, "source", 60),
        adTick: bool(x.ad_tick, "ad_tick"),
        // C1's rows say "yes" | "no" | "unknown" (supabase 998010); a true/false is read too
        reached: reachedOf(x.reached),
        setUp: bool(x.set_up, "set_up"),
      };
    }),
  };
}

// ---- Funnel (counts only: nobody is followed) ----
export type Funnel = { days: { day: string; signups: number; withTick: number }[]; totals: { signups: number; withTick: number } };
export function parseFunnel(raw: unknown): Funnel {
  const o = rec(raw, "funnel");
  const t = rec(o.totals, "totals");
  return {
    days: arr(o.days, "days", 400).map((d) => {
      const x = rec(d, "day");
      return { day: day(x.day, "day.day"), signups: int(x.signups, "day.signups"), withTick: int(x.signups_with_tick, "day.signups_with_tick") };
    }),
    totals: { signups: int(t.signups, "totals.signups"), withTick: int(t.signups_with_tick, "totals.signups_with_tick") },
  };
}

// ---- Usage and cost (GET /v1/admin/usage, which exists; by_day and per_minute are the new parts and may be missing on an older API) ----
export type UsageDay = { day: string; calls: number; minutes: number; costPaise: number; providers: { provider: string; costPaise: number }[] };
export type Usage = {
  from: string;
  to: string;
  costsRecordedSince: string | null;
  totals: { revenueText: string; costText: string; marginText: string; marginPercent: number | null; revenuePaise: number; costPaise: number; marginPaise: number };
  providers: { provider: string; role: string; costPaise: number; costText: string }[];
  businesses: { tenantId: string; name: string; demo: boolean; calls: number | null; minutes: number; revenuePaise: number; costPaise: number; marginPaise: number; negative: boolean }[];
  byDay: UsageDay[] | null;
  perMinute: { ratePaise: number; costPaise: number; marginPaise: number } | null;
};
/** `GET /v1/admin/usage/daily` (ADMIN_ANALYSIS): the days, the margin per minute, calls per business. */
export type UsageDaily = { byDay: UsageDay[]; perMinute: Usage["perMinute"]; callsByBusiness: Map<string, number> };
export function parseUsageDaily(raw: unknown): UsageDaily {
  const o = rec(raw, "usage daily");
  const pm = o.per_minute === undefined || o.per_minute === null ? null : rec(o.per_minute, "per_minute");
  return {
    byDay: arr(o.by_day, "by_day", 400).map((d) => {
      const x = rec(d, "usage day");
      return {
        day: day(x.day, "by_day.day"),
        calls: int(x.calls, "by_day.calls"),
        minutes: num(x.minutes, "by_day.minutes"),
        costPaise: int(x.cost_paise, "by_day.cost_paise", -1e15),
        providers: arr(x.providers, "by_day.providers", 60).map((p) => {
          const y = rec(p, "by_day.provider");
          return { provider: str(y.provider, "by_day.provider.provider", 40), costPaise: int(y.cost_paise, "by_day.provider.cost_paise", -1e15) };
        }),
      };
    }),
    // cost and margin are null when there were no minutes
    perMinute: pm && pm.cost_paise !== null && pm.margin_paise !== null ? { ratePaise: int(pm.rate_paise, "per_minute.rate_paise"), costPaise: int(pm.cost_paise, "per_minute.cost_paise", -1e15), marginPaise: int(pm.margin_paise, "per_minute.margin_paise", -1e15) } : null,
    callsByBusiness: new Map(
      arr(o.calls_by_business, "calls_by_business", 200).map((b) => {
        const x = rec(b, "calls_by_business");
        return [uuid(x.tenant_id, "calls_by_business.tenant_id"), int(x.calls, "calls_by_business.calls")] as const;
      }),
    ),
  };
}
/** The page's usage: the period's totals (`/usage`) with the daily answer folded in when there is one. */
export function withDaily(u: Usage, d: UsageDaily | null): Usage {
  if (!d) return u;
  return { ...u, byDay: d.byDay, perMinute: d.perMinute, businesses: u.businesses.map((b) => ({ ...b, calls: d.callsByBusiness.get(b.tenantId) ?? b.calls })) };
}

export function parseUsage(raw: unknown): Usage {
  const o = rec(raw, "usage");
  const t = rec(o.totals, "totals");
  const pm = o.per_minute === undefined || o.per_minute === null ? null : rec(o.per_minute, "per_minute");
  return {
    from: day(o.period_from, "period_from"),
    to: day(o.period_to, "period_to"),
    costsRecordedSince: o.costs_recorded_since === null || o.costs_recorded_since === undefined ? null : iso(o.costs_recorded_since, "costs_recorded_since"),
    totals: {
      revenueText: str(t.revenue_text, "revenue_text", 40),
      costText: str(t.cost_text, "cost_text", 40),
      marginText: str(t.margin_text, "margin_text", 40),
      marginPercent: optNum(t.margin_percent, "margin_percent"),
      revenuePaise: int(t.revenue_paise, "revenue_paise", -1e15),
      costPaise: int(t.cost_paise, "cost_paise", -1e15),
      marginPaise: int(t.margin_paise, "margin_paise", -1e15),
    },
    providers: arr(o.providers, "providers", 60).map((p) => {
      const x = rec(p, "provider");
      return { provider: str(x.provider, "provider", 40), role: str(x.role, "provider.role", 40), costPaise: int(x.cost_paise, "provider.cost_paise", -1e15), costText: str(x.cost_text, "provider.cost_text", 40) };
    }),
    businesses: arr(o.businesses, "businesses", 500).map((b) => {
      const x = rec(b, "business");
      return {
        tenantId: uuid(x.tenant_id, "tenant_id"),
        name: str(x.name, "name", 200),
        demo: bool(x.demo, "demo"),
        calls: x.calls === undefined || x.calls === null ? null : int(x.calls, "calls"),
        minutes: num(x.minutes, "minutes"),
        revenuePaise: int(x.revenue_paise, "revenue_paise", -1e15),
        costPaise: int(x.cost_paise, "cost_paise", -1e15),
        marginPaise: int(x.margin_paise, "margin_paise", -1e15),
        negative: bool(x.negative_margin, "negative_margin"),
      };
    }),
    byDay:
      o.by_day === undefined || o.by_day === null
        ? null
        : arr(o.by_day, "by_day", 400).map((d) => {
            const x = rec(d, "usage day");
            return {
              day: day(x.day, "by_day.day"),
              calls: int(x.calls, "by_day.calls"),
              minutes: num(x.minutes, "by_day.minutes"),
              costPaise: int(x.cost_paise, "by_day.cost_paise", -1e15),
              providers: arr(x.providers, "by_day.providers", 60).map((p) => {
                const y = rec(p, "by_day.provider");
                return { provider: str(y.provider, "by_day.provider.provider", 40), costPaise: int(y.cost_paise, "by_day.provider.cost_paise", -1e15) };
              }),
            };
          }),
    perMinute: pm ? { ratePaise: int(pm.rate_paise, "per_minute.rate_paise"), costPaise: int(pm.cost_paise, "per_minute.cost_paise", -1e15), marginPaise: int(pm.margin_paise, "per_minute.margin_paise", -1e15) } : null,
  };
}

// ---- Customer health ----
export type HealthRow = { tenantId: string; name: string; town: string; detail: string; since: string | null };
export type Health = { quiet: HealthRow[]; lowCredit: HealthRow[]; paused: HealthRow[]; failedPayments: HealthRow[] };
const healthRows = (v: unknown, what: string): HealthRow[] =>
  arr(v, what, 500).map((r) => {
    const x = rec(r, what);
    return { tenantId: uuid(x.tenant_id, `${what}.tenant_id`), name: str(x.name, `${what}.name`, 200), town: x.town === undefined || x.town === null ? "" : str(x.town, `${what}.town`, 200), detail: str(x.detail_text, `${what}.detail_text`, 200), since: x.since === undefined || x.since === null ? null : iso(x.since, `${what}.since`) };
  });
export function parseHealth(raw: unknown): Health {
  const o = rec(raw, "health");
  return { quiet: healthRows(o.quiet_7d, "quiet_7d"), lowCredit: healthRows(o.low_credit, "low_credit"), paused: healthRows(o.paused, "paused"), failedPayments: healthRows(o.failed_payments, "failed_payments") };
}

// ---- Support numbers ----
export type SupportNumbers = {
  open: number;
  waiting: number;
  closed: number;
  firstReply: { median: number; p90: number } | null;
  days: { day: string; opened: number; closed: number }[];
  byBusiness: { tenantId: string; name: string; tickets: number; open: number }[];
};
export function parseSupportNumbers(raw: unknown): SupportNumbers {
  const o = rec(raw, "support numbers");
  const fr = o.first_reply_minutes === null || o.first_reply_minutes === undefined ? null : rec(o.first_reply_minutes, "first_reply_minutes");
  return {
    open: int(o.open, "open"),
    waiting: int(o.waiting, "waiting"),
    closed: int(o.closed, "closed"),
    firstReply: fr ? { median: num(fr.median, "first_reply_minutes.median"), p90: num(fr.p90, "first_reply_minutes.p90") } : null,
    days: arr(o.days, "days", 400).map((d) => {
      const x = rec(d, "day");
      return { day: day(x.day, "day.day"), opened: int(x.opened, "day.opened"), closed: int(x.closed, "day.closed") };
    }),
    byBusiness: arr(o.by_business, "by_business", 50).map((b) => {
      const x = rec(b, "by_business");
      return { tenantId: uuid(x.tenant_id, "by_business.tenant_id"), name: str(x.name, "by_business.name", 200), tickets: int(x.tickets, "by_business.tickets"), open: int(x.open, "by_business.open") };
    }),
  };
}

// ---- the period: India dates, `from` and `to` inclusive, at most a year ----
export type Period = { from: string; to: string; key: "7d" | "30d" | "90d" };
export const PERIODS = [
  { key: "7d", days: 7, label: "Last 7 days" },
  { key: "30d", days: 30, label: "Last 30 days" },
  { key: "90d", days: 90, label: "Last 90 days" },
] as const;
/** Today in India (the API's dates are India dates). */
export function indiaDay(now: Date): string {
  return new Date(now.getTime() + 330 * 60_000).toISOString().slice(0, 10);
}
export function periodOf(v: unknown, now: Date): Period {
  const p = PERIODS.find((x) => x.key === v) ?? PERIODS[1];
  const to = indiaDay(now);
  const from = new Date(Date.parse(`${to}T00:00:00Z`) - (p.days - 1) * 86_400_000).toISOString().slice(0, 10);
  return { from, to, key: p.key };
}

// ---- the API ----
const q = (p: Period) => `from=${p.from}&to=${p.to}`;
export const apiSignups = async (token: string, p: Period) => parseSignups(await apiRequest(`/v1/admin/analysis/signups?${q(p)}`, token));
export const apiFunnel = async (token: string, p: Period) => parseFunnel(await apiRequest(`/v1/admin/analysis/funnel?${q(p)}`, token));
export const apiUsage = async (token: string, p: Period): Promise<Usage> => {
  // the daily part is ADMIN_ANALYSIS (404 while it is off): the totals are drawn without it
  const [totals, daily] = await Promise.all([
    apiRequest(`/v1/admin/usage?${q(p)}&limit=100`, token),
    apiRequest(`/v1/admin/usage/daily?${q(p)}`, token).then(parseUsageDaily, (e: unknown) => {
      if (e instanceof ApiRequestError && e.status === 404) return null;
      throw e;
    }),
  ]);
  return withDaily(parseUsage(totals), daily);
};
export const apiHealth = async (token: string) => parseHealth(await apiRequest("/v1/admin/analysis/health", token));
export const apiSupportNumbers = async (token: string, p: Period) => parseSupportNumbers(await apiRequest(`/v1/admin/analysis/support?${q(p)}`, token));

// ---- the made-up sample (STAFF_CONSOLE=mock): the same shapes, so the pages are drawn by the same readers ----
const tid = (n: number) => `a1b2c3d4-0000-4000-8000-00000000000${n % 10}`;
function daysBack(p: Period): string[] {
  const out: string[] = [];
  for (let t = Date.parse(`${p.from}T00:00:00Z`); t <= Date.parse(`${p.to}T00:00:00Z`); t += 86_400_000) out.push(new Date(t).toISOString().slice(0, 10));
  return out;
}
const wave = (i: number, base: number, span: number) => base + ((i * 7 + 3) % span);
export function sampleSignupsJson(p: Period, withNames: boolean) {
  // a viewer gets the counts and no rows (C1's doc)
  const days = daysBack(p).map((d, i) => ({ day: d, count: wave(i, 1, 6) }));
  const total = days.reduce((s, d) => s + d.count, 0);
  // the business types come from the pack registry (never named in code); the sample's people are made up
  const kinds = SITE_PACKS.map((x) => x.slug);
  const kind = (i: number) => kinds[i % Math.max(1, kinds.length)] ?? "other";
  const people = [
    ["Sample Bricks", 0, "Anantapur", "te"],
    ["Sample Silks", 1, "Dharmavaram", "te"],
    ["Sample Tuition", 2, "Bengaluru", "kn"],
    ["Sample Depot", 0, "Jaipur", "hi"],
    ["Sample Sarees", 1, "Mysuru", "kn"],
    ["Sample Play School", 2, "Hyderabad", "en"],
  ] as const;
  return {
    period_from: p.from,
    period_to: p.to,
    total,
    days,
    by_language: [{ key: "te", count: Math.round(total * 0.45) }, { key: "kn", count: Math.round(total * 0.2) }, { key: "hi", count: Math.round(total * 0.2) }, { key: "en", count: total - Math.round(total * 0.45) - 2 * Math.round(total * 0.2) }],
    by_business_type: [{ key: kind(0), count: Math.round(total * 0.4) }, { key: kind(1), count: Math.round(total * 0.35) }, { key: kind(2), count: total - Math.round(total * 0.4) - Math.round(total * 0.35) }],
    by_source: [],
    ad_tick: { yes: 0, no: total },
    reached: { yes: 9, no: 0, unknown: total - 9 },
    set_up: { yes: 3, no: total - 3 },
    items: !withNames ? [] : people.map(([name, k, city, lang], i) => ({
      id: `c0ffee00-0000-4000-8000-00000000000${i}`,
      created_at: new Date(Date.parse(`${p.to}T05:30:00Z`) - i * 26 * 3_600_000).toISOString(),
      name: withNames ? name : null,
      business_type: kind(k),
      city,
      language: lang,
      source: null,
      ad_tick: false,
      reached: i < 3 ? true : null,
      set_up: i === 0,
    })),
  };
}
export function sampleFunnelJson(p: Period) {
  const days = daysBack(p).map((d, i) => ({ day: d, signups: wave(i, 1, 6), signups_with_tick: 0 }));
  return { days, totals: { signups: days.reduce((s, d) => s + d.signups, 0), signups_with_tick: 0 } };
}
export function sampleUsageJson(p: Period) {
  const by_day = daysBack(p).map((d, i) => {
    const minutes = wave(i, 40, 50);
    const stt = minutes * 60;
    const tts = minutes * 90;
    const line = minutes * 70;
    return { day: d, calls: Math.round(minutes / 2.4), minutes, cost_paise: stt + tts + line, providers: [{ provider: "sarvam", cost_paise: stt }, { provider: "cartesia", cost_paise: tts }, { provider: "voicelink", cost_paise: line }] };
  });
  const minutes = by_day.reduce((s, d) => s + d.minutes, 0);
  const cost = by_day.reduce((s, d) => s + d.cost_paise, 0);
  const revenue = minutes * 500;
  const rupees = (paise: number) => `₹${Math.round(paise / 100).toLocaleString("en-IN")}`;
  const sum = (name: string) => by_day.reduce((s, d) => s + (d.providers.find((x) => x.provider === name)?.cost_paise ?? 0), 0);
  return {
    period_from: p.from,
    period_to: p.to,
    costs_recorded_since: "2026-11-13T00:00:00Z",
    totals: { revenue_paise: revenue, cost_paise: cost, margin_paise: revenue - cost, margin_percent: Math.round(((revenue - cost) / revenue) * 1000) / 10, revenue_text: rupees(revenue), cost_text: rupees(cost), margin_text: rupees(revenue - cost) },
    providers: [
      { provider: "voicelink", role: "phone line", cost_paise: sum("voicelink"), cost_text: rupees(sum("voicelink")), units: {} },
      { provider: "cartesia", role: "voice", cost_paise: sum("cartesia"), cost_text: rupees(sum("cartesia")), units: {} },
      { provider: "sarvam", role: "hearing", cost_paise: sum("sarvam"), cost_text: rupees(sum("sarvam")), units: {} },
    ],
    businesses: [
      ["Sri Venkateswara Bricks", 0.46, false],
      ["Lakshmi Silks", 0.31, false],
      ["Bright Minds Tuition", 0.2, false],
      ["Demo: Raju Hardware", 0.03, true],
    ].map(([name, share, demo], i) => {
      const m = Math.round(minutes * Number(share));
      const c = Math.round(cost * Number(share));
      const r = demo ? 0 : m * 500;
      return { tenant_id: tid(i), name, demo, calls: Math.round(m / 2.4), minutes: m, revenue_paise: r, cost_paise: c, margin_paise: r - c, negative_margin: r - c < 0, messages_sent: 0, lead_searches: 0 };
    }),
    by_day,
    per_minute: { rate_paise: 500, cost_paise: Math.round(cost / minutes), margin_paise: 500 - Math.round(cost / minutes) },
  };
}
export function sampleHealthJson(now: Date) {
  const ago = (d: number) => new Date(now.getTime() - d * 86_400_000).toISOString();
  return {
    quiet_7d: [{ tenant_id: tid(2), name: "Bright Minds Tuition", town: "Bengaluru", detail_text: "No calls for 9 days", since: ago(9) }],
    low_credit: [
      { tenant_id: tid(1), name: "Lakshmi Silks", town: "Dharmavaram", detail_text: "₹40 left", since: ago(1) },
      { tenant_id: tid(4), name: "Kaveri Sarees", town: "Mysuru", detail_text: "₹120 left", since: ago(2) },
    ],
    paused: [{ tenant_id: tid(3), name: "Sharma Cement Depot", town: "Jaipur", detail_text: "Paused by support", since: ago(3) }],
    failed_payments: [],
  };
}
export function sampleSupportNumbersJson(p: Period) {
  const days = daysBack(p).map((d, i) => ({ day: d, opened: wave(i, 0, 4), closed: wave(i + 2, 0, 4) }));
  return {
    open: 3,
    waiting: 2,
    closed: days.reduce((s, d) => s + d.closed, 0),
    first_reply_minutes: { median: 42, p90: 190 },
    days,
    by_business: [
      { tenant_id: tid(1), name: "Lakshmi Silks", tickets: 4, open: 1 },
      { tenant_id: tid(0), name: "Sri Venkateswara Bricks", tickets: 3, open: 1 },
      { tenant_id: tid(2), name: "Bright Minds Tuition", tickets: 1, open: 1 },
    ],
  };
}
