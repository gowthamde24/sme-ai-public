import type { Arrival, CallState, Page, Queued, SourceKey, Summary } from "./types";

/** INSTANT_LEADS_SCREENS=mock (review pictures and tests only, never a real workspace's setting): made-up rows with made-up names, in the shapes of the contract. */
const at = (minutesAgo: number) => new Date(Date.UTC(2026, 11, 1, 6, 0) - minutesAgo * 60_000).toISOString();
const uid = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

export const MOCK_SUMMARY: Summary = {
  sources: (
    [
      ["all", "connected", 3, 4],
      ["meta_ads", "not_available", 0, 0],
      ["instagram_dm", "not_available", 0, 0],
      ["whatsapp", "not_connected", 0, 0],
      ["website", "connected", 2, 3],
      ["google_sheets", "needs_attention", 1, 1],
      ["portals", "not_connected", 0, 0],
      ["other", "not_connected", 0, 0],
    ] as const
  ).map(([key, state, count7d, countTotal]) => ({ key, state, count7d, countTotal, lastAt: countTotal ? at(12) : null, pendingCount: 0 })),
  waitingFirstCall: 1,
  needsRetry: 1,
  mode: "off",
  ruleOn: true,
};

const ARRIVALS: Arrival[] = [
  { id: uid(1), leadId: uid(101), name: "Sample Person A", source: "website", repeat: false, receivedAt: at(12), message: "Sample message: price for a bridal set?", call: { state: "waiting", at: at(2), result: null, reason: null } },
  { id: uid(2), leadId: uid(102), name: null, source: "google_sheets", repeat: false, receivedAt: at(95), message: null, call: { state: "retry", at: at(-30), result: "no_answer", reason: null } },
  { id: uid(3), leadId: uid(103), name: "Sample Person B", source: "website", repeat: true, receivedAt: at(1500), message: "Sample message: are you open on Sunday?", call: { state: "called", at: at(1495), result: "connected", reason: null } },
  { id: uid(4), leadId: uid(104), name: "Sample Person C", source: "website", repeat: false, receivedAt: at(20000), message: null, call: { state: "stopped", at: null, result: null, reason: "no_consent" } },
];
const QUEUE: Queued[] = [
  { leadId: uid(101), name: "Sample Person A", source: "website", receivedAt: at(12), group: "waiting_first_call", dueAt: at(2), attempts: 0, lastResult: null, held: "calling_off" },
  { leadId: uid(102), name: null, source: "google_sheets", receivedAt: at(95), group: "needs_retry", dueAt: at(-30), attempts: 1, lastResult: "no_answer", held: null },
];
const of = <T extends { source: SourceKey }>(rows: T[], source: SourceKey) => rows.filter((r) => source === "all" || r.source === source);
export const mockActivity = (source: SourceKey, call: CallState | null): Page<Arrival> => ({ items: of(ARRIVALS, source).filter((r) => call === null || r.call.state === call), nextCursor: null });
export const mockQueue = (source: SourceKey): Page<Queued> => ({ items: of(QUEUE, source), nextCursor: null });
