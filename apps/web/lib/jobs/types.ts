/**
 * JOBS (decision-ai-team.md, owner 19 Nov 2026): everything the assistant does for the shop is a JOB, a plain sentence card with an on/off switch and its results. The shape is C1's FINAL 1.0 contract (contracts/jobs-contract-DRAFT.md; lib/api/jobs.ts parses it): the API sends CODES with PARAMS (never prose); the web holds the sentences in four languages (`jobs.*` words). Until C1's API is live the screens run on `lib/jobs/mock.ts` (JOBS=mock).
 */
/** `payment_reminders` is v1.1: the closed list keeps the word, but the API sends NO job of that kind in v1 and nothing here may rely on one (the redirect from /campaigns falls back to the Jobs page). */
export const JOB_KINDS = ["speed_to_lead", "answer_calls", "followups", "store_visits", "offers", "researcher", "payment_reminders", "custom"] as const;
export type JobKind = (typeof JOB_KINDS)[number];

/** running = on and working, waiting = needs the owner (an OK), failed = something did not go, done = finished its work today, paused = switched off. */
export const JOB_STATUSES = ["running", "waiting", "failed", "done", "paused"] as const;
export type JobStatus = (typeof JOB_STATUSES)[number];

export type JobParams = Readonly<Record<string, string | number>>;
export type JobResult = { code: string; params: JobParams };

/** Why a job cannot run yet, the closed list of the contract (`plan_gate.code`): the plan or the setup blocks it. The web holds one short note for each (`jobs.gate.<code>`). */
export const PLAN_GATES = ["billing_blocked", "no_number", "no_whatsapp", "minutes_used"] as const;
/** `no_name` (no business name yet) is the web's own, from the API's `business_name_missing` (lib/api/jobs-parse.ts). */
export type PlanGate = (typeof PLAN_GATES)[number] | "no_name";
export const jobGateKey = (gate: PlanGate): string => `jobs.gate.${gate}`;

export type Job = {
  id: string;
  kind: JobKind;
  /** The name the owner gave it ("Priya"); null = the plain job name. With a name, customers hear "Priya, the AI assistant of {business}". */
  customName: string | null;
  enabled: boolean;
  status: JobStatus;
  /** The one result line: a code the web has a sentence for (`jobs.res.<code>`) and its numbers. */
  result: JobResult;
  /** How many things of this job wait for the owner. */
  needsYou: number;
  lastRunAt: string | null;
  /** A failed job's one-tap fix (for example `template_needed` for 2 messages), or null. */
  fix: { code: string; count: number } | null;
  /** What blocks the job before it can run (a phone number, WhatsApp, free minutes, billing), or null. */
  planGate: PlanGate | null;
  /** It reads as off, but part of it still runs ("Call new enquiries" with one rule on and one paused; lib/api/jobs-parse.ts): a rule that calls, only rules that write, or nobody could read which. The words: `jobs.line.some_on.<word>`. */
  someOn?: SomeOn;
  /** How this job sounds to customers: the language, the voice (its first name) and the number it calls or writes from. Each may be missing (the shop's own); null = the API says nothing (older answer). A named job shows them as chips. */
  speaks?: JobSpeaks | null;
  /** Who has the job (C1, 2 Dec): the AI employee's id, or null = the main assistant; absent = an older API. `assignId` is the id `POST /assign` takes for a job (its jobs_meta row); null = the job has no such row yet, absent = an older API. */
  employeeId?: string | null;
  assignId?: string | null;
  /** The staging preview ("my business") drew this from the sample data because the API route is not there yet (lib/screens/preview.ts); never set otherwise. */
  sample?: true;
};
/** `voice` is the catalogue id, `voiceName` its first name ("Ramya"; the chip shows the name). The number is only ever the shop's. */
export type JobSpeaks = { language: string | null; voice: string | null; voiceName: string | null; number: string | null };

/** Which of the four solid chips a status wears (design/jobs.css): the colour is never the only sign, the word and an icon sit with it. */
export const CHIP_TONE: Record<JobStatus, "done" | "wait" | "fail" | "info"> = { running: "info", waiting: "wait", failed: "fail", done: "done", paused: "info" };

export const jobNameKey = (kind: JobKind): string => `jobs.kind.${kind}`;
export const jobStatusKey = (status: JobStatus): string => `jobs.status.${status}`;
/**
 * The words of a status. The API says "waiting" for a job that is ON and has something for the owner to look at (a hot lead, say) as well as for one that needs the OK. A job that is on is never told as "Waiting for your OK": right after the
 * owner gave that OK it read as if the OK had failed (seen on staging, 21 Dec 2026). The offer sender keeps the old words: what waits there IS an offer that needs the OK. Use with `{ n: needsYou }`.
 */
export const jobStatusWords = (j: { kind: JobKind; status: JobStatus; enabled: boolean; needsYou: number }): string => (j.status === "waiting" && j.enabled && j.kind !== "offers" && j.needsYou > 0 ? "jobs.status.on_waiting" : jobStatusKey(j.status));
export const jobResultKey = (code: string): string => `jobs.res.${code}`;

/** A switch that was just pressed: the result of `setJobEnabled`. */
export type SomeOn = "call" | "message" | "unread";
export type JobSwitched = { someOn?: SomeOn; id: string; enabled: boolean; status: JobStatus; /** What the API says of the job AFTER the switch (it can still be off: `line_not_switched_on`); absent with the made-up jobs. */ result?: JobResult; planGate?: PlanGate | null };

/** The Today section and the Jobs page filter the same way. */
export const JOB_FILTERS = ["all", "running", "needs_you", "paused"] as const;
export type JobFilter = (typeof JOB_FILTERS)[number];
/**
 * Where a job stands, ONE answer for the groups and the chips of the page (so they always count the same jobs): "needs" = something the owner must do (a missing phone number, WhatsApp, minutes or
 * billing: the job cannot run, so it is never plain Paused; or it waits for the OK, failed, or has things waiting), "off" = switched off or paused with nothing missing, "running" = on and well.
 */
export type JobState = "needs" | "running" | "off";
export function jobState(j: Job): JobState {
  if (j.planGate !== null) return "needs";
  if (j.someOn === "call" || j.someOn === "message") return "running";
  if (!j.enabled || j.status === "paused") return "off";
  return j.status === "waiting" || j.status === "failed" || j.needsYou > 0 ? "needs" : "running";
}
/**
 * The jobs a shop is shown (owner, 23 Dec 2026): the Lead finder is hidden at launch (calling strangers needs DLT) unless the shop uses it. The API calls it "on" for every shop, so only a row of its own (`assignId`: made when somebody switched, named, set or assigned it), a name or something waiting
 * says that; an older API that does not send the row counts as "used", so no job a shop switched on can disappear.
 */
export const shownJobs = (jobs: readonly Job[]): Job[] => jobs.filter((j) => j.kind !== "researcher" || (j.enabled && j.assignId !== null) || j.customName !== null || j.needsYou > 0);
export function filterJobs(jobs: readonly Job[], f: JobFilter): Job[] {
  if (f === "running") return jobs.filter((j) => jobState(j) === "running");
  if (f === "needs_you") return jobs.filter((j) => jobState(j) === "needs");
  if (f === "paused") return jobs.filter((j) => jobState(j) === "off");
  return [...jobs];
}

/**
 * What a `needs_you` item of `GET /jobs/today` points at (`target.type`): the contract's five words, and the ones the API passes on as Today has them (services/ai-api/app/jobs/needs.py `TARGET_TYPE`).
 * "unknown" is ours: a word this app does not know yet. The item is kept and counted; nothing may open it. `needs-targets.test.ts` reads the API's lists, so a new one fails there and not on the page.
 */
export const NEEDS_TARGETS = ["order", "lead", "call_request", "approval", "message", "billing", "support_access", "fees", "calls", "price_list", "lead_sources", "connectors", "security", "whatsapp"] as const;
export type NeedsTarget = (typeof NEEDS_TARGETS)[number];
/** One thing that waits for the owner: `{id, code, kind, at, target {type, id}}` (nothing else). Today's count is its length; Today keeps its own list for the cards. */
export type NeedsYouItem = { id: string; code: string; kind: string; at: string; target: { type: NeedsTarget | "unknown"; id: string } };

/** `GET /jobs/today` (the first paint of Today in one call): the jobs (full Job objects), what waits for the owner and the main assistant's name. */
export type TodayJobs = { jobs: Job[]; needsYou: NeedsYouItem[]; assistantName: string | null };
