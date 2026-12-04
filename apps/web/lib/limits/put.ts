/**
 * What the Limits page may send to `PUT /limits` (C1, docs/contracts/activity-limits.md section 4). The browser is not trusted, so a server action runs this first: only the known keys, each in the TIGHTER direction's own shape
 * (a switch only `false`; the daily message limit 1..20; the call discount 0..50; quiet hours that start 19..23 and end 7..10; call hours on quarter hours between 9 am and 9 pm), at least one key, nothing else. The API decides again
 * whether a value is really tighter than the one in force (422 `would_loosen`); this only keeps nonsense and loosening SHAPES from being sent. Pure and client-safe.
 */
export const OFF_KEYS = ["workspace_on", "messages_alone", "call_prices", "call_visits", "call_media", "call_dues"] as const;
export type LimitsPut = {
  workspace_on?: false;
  messages_alone?: false;
  call_prices?: false;
  call_visits?: false;
  call_media?: false;
  call_dues?: false;
  message_daily_limit?: number;
  call_discount_percent?: number;
  call_big_order_paise?: number;
  message_quiet_hours?: { start_hour: number; end_hour: number };
  call_hours?: { days: number[]; from_minute: number; to_minute: number };
};
const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const whole = (v: unknown, min: number, max: number): v is number => typeof v === "number" && Number.isInteger(v) && v >= min && v <= max;

export function checkLimitsPut(input: unknown): { ok: true; body: LimitsPut } | { ok: false; error: "invalid" } {
  if (!isRec(input)) return { ok: false, error: "invalid" };
  const out: LimitsPut = {};
  for (const [k, v] of Object.entries(input)) {
    if ((OFF_KEYS as readonly string[]).includes(k)) {
      if (v !== false) return { ok: false, error: "invalid" }; // a switch can only be switched OFF here: nothing is ever allowed from this page
      (out as Record<string, unknown>)[k] = false;
    } else if (k === "message_daily_limit") {
      if (!whole(v, 1, 20)) return { ok: false, error: "invalid" };
      out.message_daily_limit = v;
    } else if (k === "call_discount_percent") {
      if (!whole(v, 0, 50)) return { ok: false, error: "invalid" };
      out.call_discount_percent = v;
    } else if (k === "call_big_order_paise") {
      if (!whole(v, 0, 1_000_000_000_000)) return { ok: false, error: "invalid" };
      out.call_big_order_paise = v;
    } else if (k === "message_quiet_hours") {
      if (!isRec(v) || !whole(v.start_hour, 19, 23) || !whole(v.end_hour, 7, 10)) return { ok: false, error: "invalid" };
      out.message_quiet_hours = { start_hour: v.start_hour, end_hour: v.end_hour };
    } else if (k === "call_hours") {
      if (!isRec(v) || !Array.isArray(v.days) || v.days.length === 0 || v.days.length > 7 || !v.days.every((d) => whole(d, 0, 7)) || new Set(v.days).size !== v.days.length) return { ok: false, error: "invalid" };
      const from = v.from_minute;
      const to = v.to_minute;
      if (!whole(from, 540, 1260) || !whole(to, 540, 1260) || from % 15 !== 0 || to % 15 !== 0 || from >= to) return { ok: false, error: "invalid" };
      out.call_hours = { days: [...(v.days as number[])].sort((a, b) => a - b), from_minute: from, to_minute: to };
    } else return { ok: false, error: "invalid" }; // an unknown key is never passed on
  }
  return Object.keys(out).length > 0 ? { ok: true, body: out } : { ok: false, error: "invalid" };
}

/** The choices a control may offer so that the value is TIGHTER than what is in force now (the API refuses anything else with `would_loosen`). */
export const tighter = {
  /** the daily message limit: 1 up to one below today's (a limit of 1 cannot go lower) */
  messageDaily: (current: number): number[] => Array.from({ length: Math.max(0, Math.min(current, 21) - 1) }, (_, i) => i + 1),
  /** the discount: 0 up to one below today's */
  discount: (current: number): number[] => Array.from({ length: Math.max(0, Math.min(current, 51)) }, (_, i) => i),
  /** quiet hours start earlier (19 up to today's) ... */
  quietStart: (current: number): number[] => Array.from({ length: Math.max(0, Math.min(current, 23) - 19 + 1) }, (_, i) => 19 + i),
  /** ... and end later (today's up to 10) */
  quietEnd: (current: number): number[] => Array.from({ length: Math.max(0, 10 - Math.max(current, 7) + 1) }, (_, i) => Math.max(current, 7) + i),
  /** call hours start no earlier and end no later, on quarter hours */
  callFrom: (current: number, to: number): number[] => range(Math.max(current, 540), Math.min(to - 15, 1245)),
  callTo: (from: number, current: number): number[] => range(Math.max(from + 15, 555), Math.min(current, 1260)),
};
function range(a: number, b: number): number[] {
  const out: number[] = [];
  for (let m = Math.ceil(a / 15) * 15; m <= b; m += 15) out.push(m);
  return out;
}
