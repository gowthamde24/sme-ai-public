"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import type { Ago } from "@/lib/jobs/detail";
import { offReason, resultSentence } from "@/lib/jobs/result";
import { CHIP_TONE, jobGateKey, jobStatusWords, type Job } from "@/lib/jobs/types";

import { JobChip } from "../../ds/JobChip";
import type { Say } from "../../words";
import { ASKS, asksOff, AskOn, LostNote, gateHref } from "../AskOn";
import { GateNote } from "../GateNote";
import { useJobSwitch } from "../useJobSwitch";
import { jobBtnQuiet, type JobPageActions } from "./types";

/** `on` = it is running: then "Has not run yet" would contradict the chip beside it, so nothing is said. */
function lastRun(t: Say, ago: Ago | null, lastCall: string | null, on: boolean): string {
  if (lastCall) return t("jobs.job.last.call", { when: lastCall });
  if (!ago) return on ? "" : t("jobs.job.last.never");
  if (ago.unit === "now") return t("jobs.job.last.now");
  return t(`jobs.job.last.${ago.unit}`, { n: ago.n });
}

/**
 * The state of a job on its own page, and its switch (its own chunk: the page is at its route-JS ceiling). The same rules as a row of the AI Team page (JobLine): an off job says the API's own reason, one that was never set up has "Set up" instead of a
 * switch, one that no switch can help has none, turning on what calls or writes to customers is asked once, and On that changes nothing says that it is still off and why (never "Switched off" with an Undo).
 */
export function JobPower({ base, job, name, ago, lastCall = null, t, setEnabled, look, setupHref, say }: { base: string; job: Job; name: string; ago: Ago | null; /** the last incoming call, in words */ lastCall?: string | null; t: Say; /** null = the person only reads */ setEnabled: JobPageActions["setEnabled"] | null; look?: JobPageActions["look"]; /** where this job is set up; null = there is no such place */ setupHref: string | null; say: (text: string, undo: () => Promise<void>) => void }) {
  const { now, held, busy, error, lost, stuck, change, look: again } = useJobSwitch(job, setEnabled, look);
  const [ask, setAsk] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  /** The switch, and the short message with its Undo. An Undo of Off that calls or writes to customers again, and may start MORE than was running before (every paused offer; every paused rule), opens the question instead. */
  async function switchTo(next: boolean): Promise<void> {
    const more = job.kind === "offers" || job.kind === "speed_to_lead";
    if (await change(next)) say(t(next ? "jobs.job.toast.on" : "jobs.job.toast.off"), async () => (!next && more ? setAsk(true) : void (await change(!next))));
  }
  const close = () => {
    setAsk(false);
    box.current?.focus();
  };

  const some = now.someOn;
  const off = !some && (!now.enabled || now.status === "paused");
  const gate = off || some ? now.planGate : null; // something is missing: the way to fix it, not a switch
  const kind = (off || some) && !gate ? offReason(job.kind, now.result.code) : undefined;
  // a member that answers calls and has had none is not "Running" beside "Has not run yet": it is ready and waits (owner, 24 Dec 2026)
  const waits = job.kind === "answer_calls" && !off && !some && now.status === "running" && !ago && !lastCall;
  const last = lastRun(t, ago, lastCall, !off);
  const why = kind ? resultSentence(t, now.result) : t("jobs.line.paused");
  return (
    <div ref={box} tabIndex={-1} data-part="job-power" className="outline-none">
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
          {lost && off ? null : some ? (
            <span data-part="job-why" className="text-[15px] font-semibold text-ink">
              {t(`jobs.line.some_on.${some}`)}
            </span>
          ) : gate ? null : kind ? (
            <span data-part="job-why" className="text-[15px] font-semibold text-ink">
              {why}
            </span>
          ) : (
            <JobChip tone={off ? "info" : CHIP_TONE[now.status]}>{off ? why : waits ? t("jobs.status.waits_calls") : t(jobStatusWords({ ...now, kind: job.kind, needsYou: job.needsYou }), { n: job.needsYou })}</JobChip>
          )}
          {last ? (
            <span data-part="last-run" className="text-sm text-muted">
              {last}
            </span>
          ) : null}
        </div>
        {!setEnabled ? (
          // who may not change it reads how it stands, with no control that never works
          now.enabled ? <span className="text-sm font-semibold text-ink">{t("jobs.job.on")}</span> : null
        ) : (
          <span className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
            {gate ? (
              <Link href={gateHref(base, gate)} prefetch={false} data-part="job-fix" className={`${jobBtnQuiet} no-underline`}>
                {t(`jobs.line.act.${gate}`)}
              </Link>
            ) : kind === "setup" ? (
              setupHref ? (
                <Link href={setupHref} prefetch={false} data-part="job-setup" className={`${jobBtnQuiet} no-underline`}>
                  {t("jobs.set.b.con.setup")}
                </Link>
              ) : null
            ) : kind === "wait" || kind === "pause" || some === "call" || some === "message" ? null : some ? (
              <button type="button" disabled={busy || ask} onClick={() => setAsk(true)} className={`write-ctl ${jobBtnQuiet}`}>
                {t("jobs.line.turn_on")}
              </button>
            ) : (
              <>
                {now.enabled ? t("jobs.job.on") : lost ? null : t("jobs.job.off")}
                <button type="button" role="switch" aria-checked={now.enabled} aria-label={name} disabled={busy || ask} onClick={() => ((now.enabled ? asksOff(job.kind) : ASKS.includes(job.kind)) ? setAsk(true) : void switchTo(!now.enabled))} className="jb-switch-hit write-ctl -my-2 -mr-2 grid min-h-11 min-w-11 shrink-0 place-items-center disabled:opacity-60">
                  <span className="jb-switch" aria-hidden="true" data-on={now.enabled ? "" : undefined} />
                </button>
              </>
            )}
            {some || (kind === "pause" && !held) ? (
              <button type="button" disabled={busy || ask} onClick={() => void switchTo(false)} data-part="job-pause-all" className={`write-ctl ${jobBtnQuiet}`}>
                {t(some ? "jobs.line.pause_all" : "jobs.line.pause")}
              </button>
            ) : null}
          </span>
        )}
      </div>
      {ask && !now.enabled && !gate ? (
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
      {ask && now.enabled && !gate && asksOff(job.kind) ? (
        <AskOn
          name={name}
          question={t("jobs.line.off.ask")}
          yes={t("jobs.line.off.yes")}
          no={t("jobs.line.off.no")}
          onYes={() => {
            close();
            void switchTo(false);
          }}
          onNo={close}
        />
      ) : null}
      {now.planGate ? <GateNote gate={now.planGate} t={t} className="mt-3 rounded-xl bg-[var(--jb-wait-soft)] px-3 py-2.5" /> : null}
      {lost ? <LostNote text={t("jobs.line.lost")} look={t("jobs.line.look")} busy={busy} onLook={again} /> : null}
      {error || stuck ? (
        <p role="alert" className="m-0 mt-2 text-sm text-red-text">
          {error ?? t("jobs.line.still_off", { why: now.planGate ? t(jobGateKey(now.planGate)) : kind ? why : "" }).trim()}
        </p>
      ) : null}
    </div>
  );
}
