import { SIGN_IN_AGAIN } from "./step-up";

/**
 * The words of the staff console's Privacy page (docs/contracts/admin-privacy-requests.md, 16 Dec 2026). English only, like the rest of the console. Client-safe: nothing imported (the page's small forms load it in the browser).
 */
export const GRIEVANCE_KINDS = ["access", "correction", "erasure", "withdraw_consent", "complaint", "other"] as const;
export type GrievanceKind = (typeof GRIEVANCE_KINDS)[number];
export const GRIEVANCE_STATUSES = ["received", "acknowledged", "in_progress", "resolved", "rejected"] as const;
export type GrievanceStatus = (typeof GRIEVANCE_STATUSES)[number];
/** The steps staff can record (`received` is where every request starts). */
export const GRIEVANCE_STEPS = ["acknowledged", "in_progress", "resolved", "rejected"] as const;
export type GrievanceStep = (typeof GRIEVANCE_STEPS)[number];

export const PRIV = {
  title: "Privacy",
  intro: "Privacy requests and grievances from the public form. Each one has 30 days for an answer, counted on the India calendar.",
  notMailed: "The outcome is NOT mailed to the person. Write to them yourself from your own mailbox: open the request and show the contact.",
  kind: { access: "See their data", correction: "Correct their data", erasure: "Erase their data", withdraw_consent: "Withdraw consent", complaint: "Complaint", other: "Other" } as Record<GrievanceKind, string>,
  status: { received: "Received", acknowledged: "Acknowledged", in_progress: "In progress", resolved: "Resolved", rejected: "Rejected" } as Record<GrievanceStatus, string>,
  filters: { open: "Open", overdue: "Overdue", all: "All" },
  listTitle: "Requests from the public form",
  none: "No requests here.",
  older: "Older requests",
  received: "Received",
  due: "Answer by",
  notForRoleTitle: "This area is not for your role",
  notForRoleBody: "Privacy requests are for owner and support staff.",
  back: "← Privacy",
  notFound: "This request was not found, or this part is not available yet.",
  // the detail
  name: "Name",
  contact: "Contact",
  language: "Language",
  details: "What they wrote",
  closedAt: "Closed",
  resolution: "Closing note",
  history: "History",
  noHistory: "Nothing recorded yet.",
  event: { opened: "Somebody read it", status: "A step was recorded" } as Record<"opened" | "status", string>,
  masked: "Name and contact are hidden. Show them only to write back to the person.",
  showTitle: "Show contact",
  showReason: "Why do you need the contact? (in the staff log)",
  showGo: "Show contact",
  shown: "Shown in clear for you only. Reading it is in the staff log.",
  reasonShort: "Say why, in 3 to 300 characters.",
  stepTitle: "Record a step",
  stepLabel: "Step",
  stepNote: "Note (needed to close: Resolved or Rejected; up to 1000 characters)",
  stepGo: "Save step",
  stepNeedsNote: "Write a note to close the request.",
  stepDone: "Saved.",
  stepSame: "It is already at that step; nothing changed.",
  closedNoSteps: "This request is closed. A closed request stays closed.",
  // the queues
  queueTitle: "Open privacy work across Stack19",
  queueIntro: "Read only. Deletions and erasures keep their waiting period and run by themselves; nothing here runs one early.",
  counts: { grievances_open: "Public requests open", grievances_overdue: "Public requests overdue", workspace_grievances_open: "Business grievances open", deletions_waiting: "Deletions waiting", exports_running: "Exports running", erasures_open: "Erasures open" } as Record<string, string>,
  deletions: "Account and workspace deletions",
  exports: "Exports",
  erasures: "Erasures",
  workspaceGrievances: "Grievances to businesses (their Owner answers)",
  deletionKind: { account: "Account", workspace: "Workspace" } as Record<string, string>,
  deletionStatus: { scheduled: "Waiting", blocked: "Blocked" } as Record<string, string>,
  blocked: { sole_owner: "the only Owner of a workspace", internal: "held by us" } as Record<string, string>,
  runsIn: (days: number) => (days <= 0 ? "Runs at the next check" : `Runs in ${days} day${days === 1 ? "" : "s"}`),
  queueNone: "Nothing waiting.",
  // waitlist removal (owner)
  wlTitle: "Remove a person from the waitlist",
  wlIntro: "Owner only. For a person who asked to be erased. Any spelling of the address or the number matches. The staff log records that it happened and why, never who.",
  wlContact: "E-mail address or phone number",
  wlReason: "Reason (3 to 300 characters)",
  wlGo: "Remove",
  wlRemoved: (n: number) => (n === 0 ? "Nobody on the waitlist matched. Nothing was removed." : `Removed (${n}).`),
  wlContactShort: "Write the e-mail address or phone number.",
  // refusals
  fail: {
    reason_required: "Say why, in 3 to 300 characters.",
    invalid: "Something is not right: check the words (a note can be up to 1000 characters, plain text).",
    step_not_possible: "That step cannot follow the current one. A closed request stays closed.",
    no_access: "Your role cannot do that.",
    not_found: "This request was not found, or this part is not available yet.",
    second_confirm_required: SIGN_IN_AGAIN,
    signed_out: "Your staff session ended. Sign in again.",
    unavailable: "That did not go through. Try again in a minute.",
  } as Partial<Record<string, string>> & { unavailable: string },
} as const;

/** The 30-day clock: "5 days left", "Due today", "2 days late" (days_left is negative when late). */
export function daysText(daysLeft: number): string {
  if (daysLeft === 0) return "Due today";
  const n = Math.abs(daysLeft);
  return `${n} day${n === 1 ? "" : "s"} ${daysLeft > 0 ? "left" : "late"}`;
}
/** The pill's tone for the clock: late = bad, a week or less = warn. A closed request is plain. */
export function daysTone(daysLeft: number, open: boolean): "" | "warn" | "bad" {
  if (!open) return "";
  return daysLeft < 0 ? "bad" : daysLeft <= 7 ? "warn" : "";
}
export const isOpen = (s: GrievanceStatus) => s !== "resolved" && s !== "rejected";
/** The steps that can follow (forward only; a closed request stays closed). */
export function nextSteps(s: GrievanceStatus): GrievanceStep[] {
  if (s === "received") return ["acknowledged", "in_progress", "resolved", "rejected"];
  if (s === "acknowledged") return ["in_progress", "resolved", "rejected"];
  if (s === "in_progress") return ["resolved", "rejected"];
  return [];
}
