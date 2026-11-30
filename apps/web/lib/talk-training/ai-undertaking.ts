/**
 * The written promise the Owner accepts before the AI mention leaves a call's opening line (C1's docs/contracts/greeting-disclosure.md, 30 Nov 2026). The WORDS COME FROM THE API and are shown exactly as it
 * returns them (the owner approved them there); the web keeps no copy. `version` is sent back with the acceptance, so that what is accepted is what was shown.
 */
export type AiUndertaking = { version: string; title: string; lead: string; points: readonly string[]; accepted: boolean; acceptedAt: string | null };

export const UNDERTAKING_VERSION = /^[A-Za-z0-9._-]{1,80}$/;

const text = (v: unknown, max: number): string | null => (typeof v === "string" && v.trim() !== "" && v.length <= max ? v : null);

/** null for a body that cannot be shown whole: a promise is never shown in part. */
export function parseAiUndertaking(json: unknown): AiUndertaking | null {
  if (typeof json !== "object" || json === null) return null;
  const r = json as Record<string, unknown>;
  const version = typeof r.version === "string" && UNDERTAKING_VERSION.test(r.version) ? r.version : null;
  const title = text(r.title, 200);
  const lead = text(r.lead, 300);
  const points = Array.isArray(r.points) && r.points.length >= 1 && r.points.length <= 8 ? r.points.map((p) => text(p, 600)) : [null];
  if (!version || !title || !lead || points.some((p) => p === null)) return null;
  return { version, title, lead, points: points as string[], accepted: r.accepted === true, acceptedAt: typeof r.accepted_at === "string" ? r.accepted_at : null };
}

/** The test mode's stand-in (SPEAKS_PANEL_SCREENS=mock): plainly not the real wording, which only the API holds. */
export const MOCK_UNDERTAKING: AiUndertaking = { version: "test-mode", title: "Test mode: the promise is shown here", lead: "In test mode:", points: ["The real wording comes from the live service.", "Nothing is accepted for real."], accepted: false, acceptedAt: null };
