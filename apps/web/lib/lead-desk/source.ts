import { listLeadTemplates } from "@/lib/api/lead-templates";
import { leadsScreens } from "@/lib/screens/flag";

import { MOCK_TEMPLATES, type LeadTemplate } from "./templates";

/**
 * Where the lead templates come from (night 4, part A1): `mock` = the made-up nine, `on` = the API, `off` = none (the sign-up is the one it always was). A template list that cannot be read is `[]`: the sign-up then shows the business
 * types as the API lists them, never a card that leads nowhere. SERVER ONLY.
 */
// The list is the same for everybody (a global route, no token) and changes only with a release: one copy per server for ten minutes, asked once at a time (job fast-taps, 31 Dec 2026: Today waited for it before starting anything else). A copy that cannot be renewed is kept
// rather than showing no templates; with none at all a failure is `[]`, as before (and is not remembered).
const FRESH_MS = 10 * 60_000;
let kept: { at: number; list: LeadTemplate[] } | null = null;
let asking: Promise<LeadTemplate[]> | null = null;
const RETRY_MS = 30_000; // after a failed ask nobody asks again for this long (every Today of every person would otherwise ask a failing route again and again)
let failedAt = 0;

/** For a test. */
export function forgetTemplates(): void {
  kept = null;
  asking = null;
  failedAt = 0;
}

export async function readTemplates(): Promise<LeadTemplate[]> {
  const mode = leadsScreens();
  if (mode === "off") return [];
  if (mode === "mock") return [...MOCK_TEMPLATES];
  if (kept && Date.now() - kept.at < FRESH_MS) return [...kept.list];
  if (failedAt && Date.now() - failedAt < RETRY_MS) return kept ? [...kept.list] : [];
  asking ??= listLeadTemplates()
    .then((list) => ((kept = { at: Date.now(), list }), (failedAt = 0), list))
    .finally(() => {
      asking = null;
    });
  try {
    return [...(await asking)];
  } catch {
    failedAt = Date.now();
    return kept ? [...kept.list] : [];
  }
}
