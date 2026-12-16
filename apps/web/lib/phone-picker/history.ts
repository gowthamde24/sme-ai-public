import { ApiAuthError, apiRequest } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { numberHistory } from "@/lib/screens/flag";

/**
 * One number's history (C1's #1499, 16 Dec 2026): `GET /v1/tenants/{t}/numbers/{id}/history` (any member; counts and dates only) ->
 * `{id, number, display, bought_on, rent?: {status: active|grace|held, price_paise, paid_until, grace_until?}, calls: {total, answered, last_30_days, inbound, outbound, last_at?}}`.
 * Shown under each number on Phone numbers while NUMBER_HISTORY is on. A number whose history cannot be read simply has none (the page stays as it was). SERVER ONLY.
 */
export type NumberHistory = {
  boughtOn: string;
  rent: { status: "active" | "grace" | "held"; pricePaise: number; paidUntil: string; graceUntil: string | null } | null;
  calls: { total: number; answered: number; last30: number; inbound: number; outbound: number; lastAt: string | null };
};

const when = (v: unknown): string | null => (typeof v === "string" && v.length <= 40 && !Number.isNaN(Date.parse(v)) ? v : null);
const count = (v: unknown): number => (typeof v === "number" && Number.isInteger(v) && v >= 0 && v < 10_000_000 ? v : 0);

export function parseHistory(json: unknown): NumberHistory | null {
  if (typeof json !== "object" || json === null) return null;
  const x = json as Record<string, unknown>;
  const boughtOn = when(x.bought_on);
  if (!boughtOn) return null;
  const r = typeof x.rent === "object" && x.rent !== null ? (x.rent as Record<string, unknown>) : null;
  const status = r ? (["active", "grace", "held"] as const).find((s) => s === r.status) : undefined;
  const paidUntil = r ? when(r.paid_until) : null;
  const rent = r && status && paidUntil && typeof r.price_paise === "number" && Number.isInteger(r.price_paise) && r.price_paise >= 0 ? { status, pricePaise: r.price_paise, paidUntil, graceUntil: when(r.grace_until) } : null;
  const c = typeof x.calls === "object" && x.calls !== null ? (x.calls as Record<string, unknown>) : {};
  return { boughtOn, rent, calls: { total: count(c.total), answered: count(c.answered), last30: count(c.last_30_days), inbound: count(c.inbound), outbound: count(c.outbound), lastAt: when(c.last_at) } };
}

/** The made-up history for the test screen (`mock`). */
export const sampleHistory = (): NumberHistory => ({
  boughtOn: "2026-11-15T10:30:00+05:30",
  rent: { status: "active", pricePaise: 49900, paidUntil: "2027-01-14T23:59:59+05:30", graceUntil: null },
  calls: { total: 42, answered: 37, last30: 18, inbound: 30, outbound: 12, lastAt: "2026-12-15T17:05:00+05:30" },
});

/** The history of each of these numbers that could be read, by number id (the numbers are read one at a time; a shop has at most two). */
export async function readHistories(token: string, tenantId: string, ids: string[]): Promise<Record<string, NumberHistory>> {
  const mode = numberHistory();
  if (mode === "off" || !isCanonicalUuid(tenantId)) return {};
  const good = ids.filter(isCanonicalUuid).slice(0, 4);
  if (mode === "mock") return Object.fromEntries(good.map((id) => [id, sampleHistory()]));
  const out: Record<string, NumberHistory> = {};
  for (const id of good) {
    try {
      const h = parseHistory(await apiRequest(`/v1/tenants/${tenantId}/numbers/${id}/history`, token));
      if (h) out[id] = h;
    } catch (error) {
      if (error instanceof ApiAuthError) throw error;
    }
  }
  return out;
}
