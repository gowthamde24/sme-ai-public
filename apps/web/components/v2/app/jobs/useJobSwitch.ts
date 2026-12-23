"use client";

import { useState } from "react";

import type { Job, JobResult, JobSwitched } from "@/lib/jobs/types";

import type { Reply } from "../cc/kit";

/** A job that was just switched, before (or without) the API's own word on it. */
const NO_RESULT: JobResult = { code: "", params: {} };

/**
 * The switch of a job, ONE rule for the job's page, the AI Team page and Today. Nothing is shown before the API's answer: "Paused" may only stand there when the calls really stopped (third review of #1738).
 * `stuck` = Turn on was pressed and the job is still off; `lost` = no answer came, so nobody knows. `change` says whether it is now as asked.
 */
export function useJobSwitch(job: Job, setEnabled: ((next: boolean) => Promise<Reply<JobSwitched>>) | null) {
  const [now, setNow] = useState({ enabled: job.enabled, status: job.status, result: job.result, planGate: job.planGate, someOn: job.someOn === true });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lost, setLost] = useState(false);
  const [stuck, setStuck] = useState(false);
  async function change(next: boolean): Promise<boolean> {
    if (!setEnabled) return false;
    setError(null);
    setLost(false);
    setStuck(false);
    setBusy(true);
    const r = await setEnabled(next).catch(() => null);
    setBusy(false);
    if (!r || (!r.ok && (r.kind === "unavailable" || r.kind === "other"))) {
      setLost(true);
      return false;
    }
    if (!r.ok) {
      setError(r.error);
      return false;
    }
    const d = r.data;
    setNow((was) => ({ enabled: d.enabled, status: d.status, result: d.result ?? NO_RESULT, planGate: d.planGate === undefined ? was.planGate : d.planGate, someOn: d.someOn === true }));
    setStuck(next && !d.enabled && !d.someOn);
    return d.enabled === next && !d.someOn;
  }
  return { now, busy, error, lost, stuck, change };
}
