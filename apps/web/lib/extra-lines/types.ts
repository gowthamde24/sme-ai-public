/**
 * Extra lines (owner, 26 Nov 2026; C1's `GET/POST /v1/tenants/{t}/extra-lines`, docs/contracts/extra-lines.md; owner's price 23 Dec): a shop's "calls at once" are ONE line included (whatever its number of numbers) plus the extra
 * lines the Owner bought, Rs 199 a month each, taken from the credits. The screen reads the price and `included` from the API. Pure: no fetch, no React. The words of a refusal are closed words; the screen says them in plain language, never the server's text.
 */
export const LINE_STATUSES = ["active", "grace", "paused", "ended"] as const;
export type LineStatus = (typeof LINE_STATUSES)[number];
/** One extra line: `working` = it counts as a call at once now (paid, and its channel is bought); `paidUntil` = the end of the paid month (an ISO time). */
export type ExtraLine = { id: string; status: LineStatus; working: boolean; paidUntil: string; cancelAtEnd: boolean; graceUntil: string | null };
export type ExtraLines = { enabled: boolean; priceRupees: number; cap: number; numbers: number; included: number; total: number; canAdd: boolean; extra: ExtraLine[]; /** the newest purchase of the last day got no channel and its money went back */ lastNotAdded?: boolean };

/** Why a line could not be added or changed: closed words (`409 lines_unavailable`). */
/** `not_added` (C1 #1736): the line of THIS press failed and was refunded; the next press is a fresh purchase (a new key). */
export const REFUSAL_REASONS = ["paused", "at_limit", "no_number", "not_enough_credits", "server_full", "lines_coming", "lines_later", "not_found", "unavailable", "not_added"] as const;
export type RefusalReason = (typeof REFUSAL_REASONS)[number];
export type Refusal = { ok: false; error: "invalid" | "forbidden" | "step_up" | "unavailable" | "down"; reason?: RefusalReason };
export type LineResult = { ok: true } | Refusal;
/** One move of the card, ready to run (the action bound to its arguments). */
export type LineMove = () => Promise<LineResult>;
/** What the card can do (server actions bound to the workspace): add a line with the key of one press, cancel a line, keep it. */
export type LineActions = { add: (key: string) => Promise<LineResult>; cancel: (id: string) => Promise<LineResult>; keep: (id: string) => Promise<LineResult> };

/** One press of "Add the line" has one key: the same key twice is the same line (the server keeps it). 8 to 64 letters, digits, dash and underscore. */
export const isKey = (v: unknown): v is string => typeof v === "string" && /^[A-Za-z0-9_-]{8,64}$/.test(v);
export const isLineId = (v: unknown): v is string => typeof v === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);

/** The most lines a workspace is given by default, the included one counted (owner, 24 Dec 2026); Stack19 raises it for one workspace (the API says the real number in `cap`). */
export const DEFAULT_CAP = 10;
export const MOCK_PRICE = 199;
export const MOCK_CREDITS = 600;   // the test screen's made-up credits: three lines are paid (3 x 199), the fourth is refused ("not enough credits")

/** The test screen's answer (EXTRA_LINES=mock) for a workspace with one number, `n` extra lines bought, and `cancelled` of them cancelled for the end of the month. */
export function mockOverview(n: number, cancelled: number, now: number = Date.now()): ExtraLines {
  const paidUntil = new Date(now + 26 * 24 * 3600 * 1000).toISOString();
  const extra: ExtraLine[] = Array.from({ length: n }, (_, i) => ({ id: `00000000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`, status: "active", working: true, paidUntil, cancelAtEnd: i < cancelled, graceUntil: null }));
  return { enabled: true, priceRupees: MOCK_PRICE, cap: DEFAULT_CAP, numbers: 1, included: 1, total: 1 + n, canAdd: 1 + n < DEFAULT_CAP, extra };
}
