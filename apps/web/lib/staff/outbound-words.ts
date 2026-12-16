/**
 * The words of the staff console's "Outgoing calls" page (C1's docs/contracts/admin-outbound.md, 16 Dec 2026). English only, on purpose (internal screen, see ./words.ts): no i18n. Staff screens may show a percentage and
 * name the API's switches. Client-safe: nothing imported.
 */

/** The gate's closed words (services/ai-api/app/telephony/gate.py REASONS) in plain staff words, for "Refused today". A word this table does not know yet is written from the word itself, never as a bare code. */
export const REFUSAL_WORDS: Record<string, string> = {
  telephony_off: "Telephony is off",
  live_not_confirmed: "Live mode not confirmed",
  bad_number: "Not a valid phone number",
  not_on_sandbox_list: "Not on the test-number list (sandbox)",
  not_approved: "Calling not approved for this business",
  workspace_paused: "The business's assistant is paused",
  billing_blocked: "Billing problem (no balance or payment due)",
  purpose_not_allowed: "Call purpose not allowed",
  school_rule: "A school rule stopped it",
  outside_window: "Outside the business's calling window",
  outside_hours: "Outside the allowed calling hours",
  holiday: "Holiday",
  weekly_limit: "Weekly limit for that person reached",
  daily_cap: "Daily limit of calls for the workspace reached",
  minutes_cap: "Minutes limit reached",
  no_consent: "No consent recorded",
  suppressed: "The person asked not to be called",
  erased_or_archived: "The person's record was erased or archived",
  dnd: "On the Do-Not-Disturb list",
  dnd_unknown: "Do-Not-Disturb list could not be checked",
  no_ai_disclosure: "No AI disclosure set up",
  already_calling: "Already on a call with that person",
  too_many_calls: "Too many calls at once",
  no_proof_of_request: "No proof the person asked to be called",
  prospect_no_ai_call: "Prospects are not called by the AI",
  complaints_pause: "Business paused by complaints",
  enquiry_too_old: "Enquiry too old to call about",
  outbound_not_real: "Real outbound switch is off (OUTBOUND_REAL)",
  no_own_number: "The business has no verified number of its own",
  usage_not_accepted: "Number usage statement not accepted",
  outbound_paused_by_staff: "Paused by staff (this page)",
  inbound_off: "Incoming calls are off",
  no_such_line: "No such line",
  blocked_caller: "Blocked caller",
  kyc_pending: "Number KYC still pending",
  trial_not_sandbox: "Trial account: only test numbers",
  trial_account: "Trial account limit",
  trial_app_id: "Trial account: wrong app",
  trial_busy: "Trial account busy",
  trial_day_limit: "Trial account day limit reached",
};

/** "some_new_word" -> "Some new word" (a closed word the table above does not know yet). */
export function refusalText(word: string): string {
  const known = REFUSAL_WORDS[word];
  if (known) return known;
  const s = word.replace(/[_.:-]+/g, " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export const OUT_TEXT = {
  title: "Outgoing calls",
  notYetTitle: "Not available yet",
  notYetBody: "The outgoing-call controls are not on this API yet. Nothing is wrong: this page fills in once they are deployed.",
  onTitle: "Real outbound is ON",
  offTitle: "Real outbound is OFF",
  onBody: "Businesses with their own verified number and the accepted usage statement can place real outgoing calls.",
  whyOff: "Why it is off:",
  pausedSince: (when: string | null, reason: string | null) => `Paused by staff${when ? ` since ${when}` : ""}${reason ? `: “${reason}”` : "."}`,
  failClosed: "If the pause cannot be read, this page and the calls both treat it as paused.",
  switches: "Switches",
  mode: "Telephony mode (TELEPHONY_MODE)",
  modeWord: { off: "Off", sandbox: "Sandbox: test numbers only", live: "Live" } as Record<string, string>,
  liveConfirmed: "Live mode confirmed (TELEPHONY_LIVE_CONFIRMED)",
  outboundReal: "Real outbound switch (OUTBOUND_REAL: a settings release, not a button)",
  outboundEnabled: "Outgoing calling (TELEPHONY_OUTBOUND)",
  staffPause: "Staff pause (the button below)",
  yes: "Yes",
  no: "No",
  on: "On",
  off: "Off",
  paused: "Paused",
  running: "Not paused",
  unknown: "Not known",
  today: "Today (India day, real outbound only)",
  placed: "Calls placed",
  answered: "Answered",
  refused: "Refused by the call rules",
  abandoned: "Abandoned rate, last 24 hours",
  abandonedFew: "Not enough answered calls yet",
  outboundOn: "Workspaces able to place real calls",
  complaints: "Workspaces paused by complaints",
  cap: "Daily limit per workspace",
  capValue: (n: string) => `${n} calls per workspace per day`,
  noCap: "No platform limit",
  refusalsTitle: "Refused today, by reason",
  noRefusals: "No calls were refused today.",
  pauseTitle: "Pause all outgoing calls",
  resumeTitle: "Resume outgoing calls",
  pauseBody: "Stops EVERY real outgoing call at once, for every business, with no deploy. Test calls to your own phone in sandbox mode still work. Businesses see “Not called: Stack19 has paused outgoing calls for now”.",
  resumeBody: "Real outgoing calls start again for businesses that are allowed to call. Nothing that was refused while paused is called back by itself.",
  pauseButton: "Pause all outgoing calls",
  resumeButton: "Resume outgoing calls",
  reason: "Reason (for the staff log)",
  typeWord: "Type",
  toConfirm: "to confirm",
  capTitle: "Daily limit per workspace",
  capBody: "The most real outgoing calls ONE workspace may place per India day (refused calls do not count). At the limit the business sees “this workspace has reached its limit of calls for today”. Launch week: 20.",
  capField: "Calls per workspace per day (1 to 10,000)",
  capNone: "No platform limit (remove it)",
  capButton: "Save daily limit",
  ownerOnly: "Only the owner can pause outgoing calls or change the daily limit.",
} as const;

export const PAUSE_WORD = { pause: "PAUSE", resume: "RESUME" } as const;
export type PauseKind = keyof typeof PAUSE_WORD;

/** What the screen says after a press. */
export const OUT_OUTCOMES = ["paused", "resumed", "cap_set", "cap_removed", "confirm_mismatch", "reason", "invalid", "not_owner", "off", "unclear", "failed", "signed_out"] as const;
export type OutOutcome = (typeof OUT_OUTCOMES)[number];
export const OUT_DONE: Record<OutOutcome, { tone: "ok" | "warn" | "bad"; text: string }> = {
  paused: { tone: "ok", text: "All real outgoing calls are paused. Calls that were about to go out are refused with “paused by staff”." },
  resumed: { tone: "ok", text: "Outgoing calls are resumed. Businesses that are allowed to call can call again." },
  cap_set: { tone: "ok", text: "The daily limit per workspace is saved." },
  cap_removed: { tone: "ok", text: "The platform daily limit is removed." },
  confirm_mismatch: { tone: "bad", text: "The word did not match. Nothing changed." },
  reason: { tone: "bad", text: "Write a reason (3 to 300 characters). Nothing changed." },
  invalid: { tone: "bad", text: "A value is not allowed: the daily limit is a whole number from 1 to 10,000 (or tick “no platform limit”). Nothing changed." },
  not_owner: { tone: "bad", text: "Only the owner can do this. Nothing changed." },
  off: { tone: "bad", text: "The outgoing-call controls are not on this API yet. Nothing changed." },
  unclear: { tone: "warn", text: "The API answered in a way this page does not understand, so the change may or may not have gone through. The page below shows the state as it is now." },
  failed: { tone: "bad", text: "That did not go through. Nothing changed; try again in a minute." },
  signed_out: { tone: "bad", text: "You were signed out." },
};
