import { listRules } from "@/lib/api/outreach";
import { readAssistantStatus } from "@/lib/assistant-status/source";
import { jobsScreens } from "@/lib/screens/flag";

import type { Job } from "./types";

/**
 * Two things `GET /jobs` does not say about a job that is off (third review of #1738). SERVER ONLY; asked only for a job in exactly that state, so an ordinary page asks nothing more:
 * "Call new enquiries" reads `enabled: false` as soon as ONE of its rules is paused, so calls may still go out: `someOn`.
 * "Answer calls" cannot go live without a business name (`409 assistant_not_ready`), but only a missing number is a `plan_gate`: the web's own gate `no_name`.
 * What cannot be read (a role that may not, an outage) changes nothing.
 */
export async function withTruth<J extends Pick<Job, "kind" | "enabled" | "result" | "planGate" | "sample">>(token: string, tenantId: string, job: J): Promise<J & Pick<Job, "someOn">> {
  if (job.enabled || job.sample || jobsScreens() === "mock") return job; // nothing is asked for a made-up job
  const code = job.result.code;
  if (job.kind === "speed_to_lead" && ["paused_by_owner", "cap_reached", "paused_by_plan"].includes(code)) {
    const rules = await listRules(token, tenantId).catch(() => null);
    return rules?.some((r) => r.active) ? { ...job, someOn: true } : job;
  }
  if (job.kind === "answer_calls" && job.planGate === null && ["paused_by_owner", "line_not_switched_on"].includes(code)) {
    const missing = (await readAssistantStatus(token, tenantId).catch(() => null))?.missing ?? [];
    if (missing.length > 0) return { ...job, planGate: missing.includes("phone_number") ? "no_number" : "no_name" };
  }
  return job;
}
