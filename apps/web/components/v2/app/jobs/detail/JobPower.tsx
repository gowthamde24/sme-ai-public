"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import type { Ago } from "@/lib/jobs/detail";
import { OFF_REASONS, resultSentence } from "@/lib/jobs/result";
import { CHIP_TONE, jobGateKey, jobStatusWords, type Job, type JobResult } from "@/lib/jobs/types";

import { JobChip } from "../../ds/JobChip";
import type { Say } from "../../words";
import { ASKS, AskOn } from "../AskOn";
import { GateNote } from "../GateNote";
import { jobBtnQuiet, type JobPageActions } from "./types";

const NO_RESULT: JobResult = { code: "", params: {} };

function lastRun(t: Say, ago: Ago | null): string {
  if (!ago) return t("jobs.job.last.never");
  if (ago.unit === "now") return t("jobs.job.last.now");
  return t(`jobs.job.last.${ago.unit}`, { n: ago.n });
}

/**
 * The state of a job on its own page, and its switch (its own chunk: the page is at its route-JS ceiling). The same rules as a row of the AI Team page (JobLine): an off job says the API's own reason, one that was never set up has "Set up" instead of a
 * switch, one that no switch can help has none, turning on what calls or writes to customers is asked once, and On that changes nothing says that it is still off and why (never "Switched off" with an Undo).
 */
export function JobPower({ job, name, ago, t, setEnabled, setupHref, say }: { job: Job; name: string; ago: Ago | null; t: Say; /** null = the person only reads */ setEnabled: JobPageActions["setEnabled"] | null; /** where this job is set up; null = there is no such place */ setupHref: string | null; say: (text: string, undo: () => Promise<void>) => void }) {
  const [now, show] = useState({ enabled: job.enabled, status: job.status, result: job.result, planGate: job.planGate });
  // Undo is pressed later than it was made: it must put back what is there THEN, not what was there when it was made
  const last = useRef(now);
  const setNow = (v: typeof now) => show((last.current = v));
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState(false);
  const [stuck, setStuck] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);

  async function switchTo(next: boolean, quiet = false): Promise<void> {
    if (!setEnabled) return;
    const before = last.current;
    setStuck(false);
    setError(null);
    setNow({ ...before, enabled: next, status: next ? (before.status === "paused" ? "running" : before.status) : "paused", result: NO_RESULT });
    setBusy(true);
    const r = await setEnabled(next);
    setBusy(false);
    if (!r.ok) {
      setNow(before);
      setError(r.error);
      return;
    }
    setNow({ enabled: r.data.enabled, status: r.data.status, result: r.data.result ?? NO_RESULT, planGate: r.data.planGate === undefined ? before.planGate : r.data.planGate });
    if (next && !r.data.enabled) setStuck(true);
    else if (!quiet) say(t(next ? "jobs.job.toast.on" : "jobs.job.toast.off"), () => switchTo(!next, true));
  }
  const close = () => {
    setAsk(false);
    box.current?.focus();
  };

  const off = !now.enabled || now.status === "paused";
  const kind = off && !now.planGate ? OFF_REASONS[now.result.code] : undefined;
  const why = kind ? resultSentence(t, now.result) : t("jobs.line.paused");
  return (
    <div ref={box} tabIndex={-1} data-part="job-power" className="outline-none">
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
          {off && now.planGate ? null : kind ? (
            <span data-part="job-why" className="text-[15px] font-semibold text-ink">
              {why}
            </span>
          ) : (
            <JobChip tone={off ? "info" : CHIP_TONE[now.status]}>{off ? why : t(jobStatusWords({ ...now, kind: job.kind, needsYou: job.needsYou }), { n: job.needsYou })}</JobChip>
          )}
          <span data-part="last-run" className="text-sm text-muted">
            {lastRun(t, ago)}
          </span>
        </div>
        {kind === "setup" ? (
          setEnabled && setupHref ? (
            <Link href={setupHref} prefetch={false} data-part="job-setup" className={`${jobBtnQuiet} no-underline`}>
              {t("jobs.set.b.con.setup")}
            </Link>
          ) : null
        ) : kind === "wait" ? null : (
          <span className="flex items-center gap-2 text-sm font-semibold text-ink">
            {now.enabled ? t("jobs.job.on") : t("jobs.job.off")}
            <button type="button" role="switch" aria-checked={now.enabled} aria-label={name} disabled={busy || ask || !setEnabled} onClick={() => (!now.enabled && ASKS.includes(job.kind) ? setAsk(true) : void switchTo(!now.enabled))} className="jb-switch-hit write-ctl -my-2 -mr-2 grid min-h-11 min-w-11 shrink-0 place-items-center">
              <span className="jb-switch" aria-hidden="true" data-on={now.enabled ? "" : undefined} />
            </button>
          </span>
        )}
      </div>
      {ask ? (
        <AskOn
          name={name}
          question={t(`jobs.line.ask.${job.kind}`)}
          yes={t("jobs.line.turn_on")}
          no={t("jobs.dnc.add.cancel")}
          onYes={() => {
            close();
            void switchTo(true);
          }}
          onNo={close}
        />
      ) : null}
      {now.planGate ? <GateNote gate={now.planGate} t={t} className="mt-3 rounded-xl bg-[var(--jb-wait-soft)] px-3 py-2.5" /> : null}
      {error || stuck ? (
        <p role="alert" className="m-0 mt-2 text-sm text-red-text">
          {error ?? t("jobs.line.still_off", { why: now.planGate ? t(jobGateKey(now.planGate)) : why })}
        </p>
      ) : null}
    </div>
  );
}
