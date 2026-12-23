import type { JobApproval } from "./plan";
import type { JobKind } from "./types";

/**
 * Where the Owner's OK of a new team member is really given (C1, 21 Dec 2026): a draft offer, a list of calls and a plan for a list have a page of their own; a search waits on the Lead Finder; a "rule" is given by saving that team
 * member's own settings, so the place depends on its kind (`approval.id` is then the job's id). A rule and a search are NOT in Needs you on Today: a link there would lead nowhere.
 * The place is the STEP itself, not only its page: the rule's form open and filled in, the hours to save, the search that waits with its OK (the owner's dead end on production, 21 Dec 2026).
 */
const RULE_PLACE: Partial<Record<JobKind, string>> = { speed_to_lead: "/outreach/rules?all=1&add=1#new-rule", followups: "/followups/policy?ok=1", store_visits: "/visits?view=hours&ok=1" };
/** Where a job that was never set up is set up: the same steps; an offer is made by asking for one. null = there is no such step. */
export const setupPlace = (base: string, kind: JobKind): string | null => (kind === "offers" ? `${base}/jobs/new?look=offers` : RULE_PLACE[kind] ? base + RULE_PLACE[kind] : null);
export function okPlace(base: string, approval: JobApproval, kind: JobKind | null, planId: string | null = null): string {
  const id = encodeURIComponent(approval.id);
  switch (approval.kind) {
    case "offer":
      return `${base}/campaigns/${id}?tab=approve`;
    case "task":
      return `${base}/tasks/${id}`;
    case "batch":
      return `${base}/outreach/batches/${id}`;
    case "search":
      return `${base}/retailers?search=${id}#finder-box`;
    case "rule":
      // the rules page reads the plan again and fills its form with it
      if (kind === "speed_to_lead" && planId) return `${base}/outreach/rules?all=1&add=1&plan=${encodeURIComponent(planId)}#new-rule`;
      return base + ((kind && RULE_PLACE[kind]) ?? `/jobs/${id}`);
  }
}
