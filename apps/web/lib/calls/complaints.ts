/**
 * Call complaints (C1, docs/contracts/call-compliance.md, 25 Nov 2026 lawyer's opinion): `POST /call-complaints {kind, call_id?}` -> `{id, complaints_10d, warn (>= 3), paused (>= 5)}`. Five complaints recorded for the workspace in
 * ten days pause its real outbound calls by themselves (the gate answers `complaints_pause`); at three the person is warned. Pure and client-safe: the screen and the API reader share these words.
 */
export const COMPLAINT_KINDS = ["to_business", "telecom_provider", "regulator"] as const;
export type ComplaintKind = (typeof COMPLAINT_KINDS)[number];
export type ComplaintAnswer = { id: string; complaints10d: number; warn: boolean; paused: boolean };
export type ComplaintLevel = "recorded" | "warn" | "paused";

/** How serious the count is, as the API says it (warn from 3, paused from 5): `paused` wins over `warn`. */
export const complaintLevel = (a: ComplaintAnswer): ComplaintLevel => (a.paused ? "paused" : a.warn ? "warn" : "recorded");

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
export function parseComplaint(json: unknown): ComplaintAnswer | null {
  if (!isRecord(json) || typeof json.id !== "string" || json.id.length < 1 || json.id.length > 64) return null;
  const n = json.complaints_10d;
  if (typeof n !== "number" || !Number.isSafeInteger(n) || n < 0 || n > 100_000) return null;
  return { id: json.id, complaints10d: n, warn: json.warn === true || json.paused === true, paused: json.paused === true };
}
