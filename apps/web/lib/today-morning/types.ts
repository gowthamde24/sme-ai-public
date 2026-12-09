/**
 * Today's morning page as the API sends it (C1's docs/contracts/today-morning.md, `GET /v1/tenants/{id}/today/morning`, live on production since release 9l): the day's numbers with yesterday's, what is coming up,
 * what is in the way (blockers), a heads-up strip and the credits. Texts are NOT sentences: the screen words every key in the person's language. Everything is a real row or a closed word; what the API does not
 * send is null or absent and is not drawn (never estimated). Only the parts the screen draws are read. Pure.
 */
export const NUMBER_KEYS = ["calls_answered", "calls_missed", "new_enquiries", "visits_booked", "whatsapp_sent"] as const;
export type NumberKey = (typeof NUMBER_KEYS)[number];
export type Pair = { today: number; yesterday: number };
export const BLOCKERS = ["no_team_member", "team_paused", "needs_phone_number", "whatsapp_not_connected", "sending_stopped"] as const;
export type BlockerKey = (typeof BLOCKERS)[number];
export const BLOCKER_REFS = ["ai_team", "phone_numbers", "whatsapp"] as const;
export type BlockerRef = (typeof BLOCKER_REFS)[number];
export const HEADS_UP = ["credits_low", "tool_disconnected", "template_needs_change", "quiet_hours"] as const;
export type HeadsUpKind = (typeof HEADS_UP)[number];
export const COMING_KINDS = ["visit", "callback", "followup"] as const;
export type ComingKind = (typeof COMING_KINDS)[number];

export type Morning = {
  numbers: Partial<Record<NumberKey, Pair>>;
  whatsappWaiting: number | null;
  blockers: { key: BlockerKey; ref: BlockerRef | null }[];
  headsUp: { kind: HeadsUpKind }[];
  comingUp: { at: string; kind: ComingKind; who: string | null }[];
  /** the wallet in whole credits (1 credit = ₹1), or null (billing v2 off, or not readable) */
  credits: number | null;
};

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const oneOf = <T extends string>(v: unknown, all: readonly T[]): T | null => (typeof v === "string" && (all as readonly string[]).includes(v) ? (v as T) : null);
const count = (v: unknown): number | null => (typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= 10_000_000 ? v : null);

export function parseMorning(json: unknown): Morning | null {
  if (!isRec(json)) return null;
  const numbers: Morning["numbers"] = {};
  const n = isRec(json.numbers) ? json.numbers : {};
  for (const k of NUMBER_KEYS) {
    const p = n[k];
    if (isRec(p)) {
      const today = count(p.today);
      const yesterday = count(p.yesterday);
      if (today !== null && yesterday !== null) numbers[k] = { today, yesterday };
    }
  }
  const status = isRec(json.status) ? json.status : {};
  const blockers = (Array.isArray(status.blockers) ? status.blockers : []).flatMap((b) => {
    if (!isRec(b)) return [];
    const key = oneOf(b.key, BLOCKERS);
    return key ? [{ key, ref: oneOf(b.ref, BLOCKER_REFS) }] : [];
  });
  const headsUp = (Array.isArray(json.heads_up) ? json.heads_up : []).flatMap((h) => {
    const kind = isRec(h) ? oneOf(h.kind, HEADS_UP) : null;
    return kind ? [{ kind }] : [];
  });
  const comingUp = (Array.isArray(json.coming_up) ? json.coming_up : []).flatMap((c) => {
    if (!isRec(c) || typeof c.at !== "string" || Number.isNaN(Date.parse(c.at))) return [];
    const kind = oneOf(c.kind, COMING_KINDS);
    if (!kind) return [];
    const who = typeof c.who === "string" && c.who.trim() !== "" ? c.who.trim().slice(0, 80) : null;
    return [{ at: c.at, kind, who }];
  });
  const cr = isRec(json.credits) ? count(json.credits.balance) : null;
  return { numbers, whatsappWaiting: count(n.whatsapp_waiting), blockers, headsUp, comingUp: comingUp.slice(0, 20), credits: cr };
}
