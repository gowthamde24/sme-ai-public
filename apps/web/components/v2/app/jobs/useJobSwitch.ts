"use client";

import { useState } from "react";

import type { Job, JobResult, JobSwitched } from "@/lib/jobs/types";

import type { Reply } from "../cc/kit";

/** A job that was just switched, before (or without) the API's own word on it. */
const NO_RESULT: JobResult = { code: "", params: {} };

/** These change several things one after the other in the API, so a refusal may come when half of them are changed already. */
const MANY: readonly Job["kind"][] = ["speed_to_lead", "offers"];

type Answer = Promise<Reply<JobSwitched>>;

/**
 * The switch of a job, ONE rule for the job's page, the AI Team page and Today. Nothing is shown before the API's answer: "Paused" may only stand there when the calls really stopped (reviews of #1738).
 * `stuck` = Turn on was pressed and the job is still off; `lost` = nobody knows how it stands. `held` = it stays off at its limit, "Pause" has nothing to do. `change` says whether it is now as asked; `look` reads how it stands now.
 */
export function useJobSwitch(job: Job, setEnabled: ((next: boolean) => Answer) | null, read?: () => Answer) {
  const [now, setNow] = useState({ enabled: job.enabled, status: job.status, result: job.result, planGate: job.planGate, someOn: job.someOn });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lost, setLost] = useState(false);
  const [stuck, setStuck] = useState(false);
  const [held, setHeld] = useState(false);
  const take = (d: JobSwitched) => setNow((was) => ({ enabled: d.enabled, status: d.status, result: d.result ?? NO_RESULT, planGate: d.planGate === undefined ? was.planGate : d.planGate, someOn: d.someOn }));
  /** Reads the job again and shows it; null = that did not work either. */
  async function reread(): Promise<JobSwitched | null> {
    const r = await read?.().catch(() => null);
    if (!r?.ok) return null;
    take(r.data);
    return r.data;
  }
  async function change(next: boolean): Promise<boolean> {
    if (!setEnabled) return false;
    setError(null);
    setLost(false);
    setStuck(false);
    setBusy(true);
    try {
      const r = await setEnabled(next).catch(() => null);
      // no answer: the change may still be on its way, so reading now would prove nothing
      if (!r || (!r.ok && r.code === "api_unreachable")) {
        setLost(true);
        return false;
      }
      if (!r.ok) {
        const many = read !== undefined && MANY.includes(job.kind);
        const is = many ? await reread() : null;
        if (is && is.enabled === next && !is.someOn) return false; // it stands as asked after all: nothing to complain about
        if (is || (!many && r.kind !== "unavailable" && r.kind !== "other")) setError(r.error);
        else setLost(true);
        return false;
      }
      take(r.data);
      // Off at a limit that only a new limit lifts (minutes): nothing starts by itself, so there is nothing to pause
      if (!next && r.data.result?.code === "cap_reached" && !r.data.someOn) {
        setHeld(true);
        return false;
      }
      setStuck(next && !r.data.enabled && !r.data.someOn);
      return r.data.enabled === next && !r.data.someOn;
    } finally {
      setBusy(false);
    }
  }
  async function look(): Promise<void> {
    setBusy(true);
    if (await reread()) setLost(false);
    setBusy(false);
  }
  return { now, held, busy, error, lost, stuck, change, look: read && (() => void look()) };
}
