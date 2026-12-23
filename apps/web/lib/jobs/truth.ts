import { listRules } from "@/lib/api/outreach";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { jobsScreens } from "@/lib/screens/flag";

import type { Job, SomeOn } from "./types";

/** The page never waits longer than this for the second read. */
const WAIT_MS = 2500;
async function soon<T>(read: Promise<T>): Promise<T | null> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([read, new Promise<null>((done) => (timer = setTimeout(() => done(null), WAIT_MS)))]);
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/** Which rules still run: one that calls, only ones that write, or a running rule this app cannot read. null = none runs. */
function stillOn(rules: Awaited<ReturnType<typeof listRules>>): SomeOn | null {
  const odd = (r: (typeof rules)[number], ...names: string[]) => names.some((n) => r.unreadable?.includes(n));
  const on = rules.filter((r) => r.active || odd(r, "active"));
  if (on.length === 0) return null;
  const known = on.filter((r) => !odd(r, "active", "action", "channel"));
  return known.some((r) => r.channel !== "whatsapp") ? "call" : known.length === on.length ? "message" : "unread";
}

/**
 * Two things `GET /jobs` does not say about a job that is off (reviews of #1738). SERVER ONLY; asked only for a job in exactly that state, so an ordinary page asks nothing more:
 * "Call new enquiries" reads `enabled: false` as soon as ONE of its rules is paused, so calls may still go out: `someOn`.
 * "Answer calls" cannot go live without a business name (`409 assistant_not_ready`), but only a missing number is a `plan_gate`: the web's own gate `no_name`.
 * What cannot be read in time (a slow or failing read, a role that may not) is never told as "You paused it".
 */
export async function withTruth<J extends Pick<Job, "kind" | "enabled" | "result" | "planGate" | "sample">>(token: string, tenantId: string, job: J): Promise<J & Pick<Job, "someOn">> {
  if (job.enabled || job.sample || jobsScreens() === "mock") return job; // nothing is asked for a made-up job
  const code = job.result.code;
  if (job.kind === "speed_to_lead" && ["paused_by_owner", "cap_reached", "paused_by_plan"].includes(code)) {
    const rules = await soon(listRules(token, tenantId));
    const on = rules ? stillOn(rules) : "unread";
    return on ? { ...job, someOn: on } : job;
  }
  if (job.kind === "answer_calls" && job.planGate === null && ["paused_by_owner", "line_not_switched_on"].includes(code)) {
    const status = await soon(readAssistantStatus(token, tenantId));
    if (!status) return code === "paused_by_owner" ? { ...job, result: { code: "", params: {} } } : job; // plain "Paused": who paused it is not known
    if (status.missing.length > 0) return { ...job, planGate: status.missing.includes("phone_number") ? "no_number" : "no_name" };
  }
  return job;
}
