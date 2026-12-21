import type { JobApproval } from "./plan";
import type { JobKind } from "./types";

/**
 * Where the Owner's OK of a new team member is really given (C1, 21 Dec 2026): a draft offer, a list of calls and a plan for a list have a page of their own; a search waits on the Lead Finder; a "rule" is given by saving that team
 * member's own settings, so the place depends on its kind (`approval.id` is then the job's id). A rule and a search are NOT in Needs you on Today: a link there would lead nowhere.
 */
const RULE_PLACE: Partial<Record<JobKind, string>> = { speed_to_lead: "/outreach/rules?all=1", followups: "/followups/policy", store_visits: "/visits" };
export function okPlace(base: string, approval: JobApproval, kind: JobKind | null): string {
  const id = encodeURIComponent(approval.id);
  switch (approval.kind) {
    case "offer":
      return `${base}/campaigns/${id}?tab=approve`;
    case "task":
      return `${base}/tasks/${id}`;
    case "batch":
      return `${base}/outreach/batches/${id}`;
    case "search":
      return `${base}/retailers`;
    case "rule":
      return base + ((kind && RULE_PLACE[kind]) ?? `/jobs/${id}`);
  }
}
