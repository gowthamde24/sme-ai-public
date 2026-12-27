"use client";

import { StatusSwitch } from "../ds/StatusSwitch";
import Link from "next/link";
import { useRef, useState } from "react";

import { fmtDay, offReason, resultSentence } from "@/lib/jobs/result";
import { jobGateKey, jobNameKey, jobState, jobStatusWords, type Job } from "@/lib/jobs/types";

import { ASKS, asksOff, AskOn, LostNote, gateHref } from "./AskOn";
import { ICON, SpeaksChips, type JobActions } from "./JobRow";
import { useJobSwitch } from "./useJobSwitch";
import { makeT, type Words } from "../words";

/**
 * One job as a line of the OPEN list (owner chose the open layout, 24 Nov): the name, ONE honest status line (a dot and a sentence: orange only where the owner must act), and ONE action: Review (it
 * needs you), Turn on (it is paused), Set up (it was never set up) or the switch (it is running). An off job says WHY it is off, in the API's own reason; where no button can help there is none. No icon tile, no pill, no card: the line sits on the page between hairlines (the list draws them). Today keeps its own JobRow.
 * The words come from `jobs.*`; the status never says "Working on it" for a job that is off.
 */
/** The category colour of a job's bare line icon (design system, CATEGORY COLOURS): calls blue, chats green, visits violet, offers gold, finding teal. */
export const JOB_CATEGORY: Record<Job["kind"], "call" | "chat" | "visit" | "offer" | "find"> = { speed_to_lead: "call", answer_calls: "call", followups: "chat", store_visits: "visit", offers: "offer", researcher: "find", payment_reminders: "chat", custom: "chat" };

/** Where on Today the things a job counts are listed. */
const WAITS_ON_TODAY: Partial<Record<Job["kind"], string>> = { store_visits: "visits-waiting", answer_calls: "needs-you" };

const act = "inline-flex min-h-11 shrink-0 items-center self-start rounded-lg border bg-surface px-4 text-[15px] font-semibold text-ink sm:self-center";

export function JobLine({ job, words, base, actions, plain = false }: { job: Job; words: Words; base: string; actions: JobActions | null; /** the AI Team page: one plain line that says what the job does; the state only when it is not simply running (Today keeps the results) */ plain?: boolean }) {
  const Icon = ICON[job.kind];
  const t = makeT(words);
  const { now, held, busy, error, lost, stuck, change, look } = useJobSwitch(job, actions && ((next) => actions.setEnabled(job.id, next)), actions?.look && (() => actions.look!(job.id)));
  const box = useRef<HTMLDivElement>(null);
  const [ask, setAsk] = useState(false);
  const called = job.customName ?? t(jobNameKey(job.kind));
  const href = `${base}/jobs/${job.id}`;
  const blocked = now.planGate !== null; // something is missing: the job cannot run, so it is never plain Paused
  const some = now.someOn; // it reads as off, but part of it still runs
  const partly = some === "call" || some === "message"; // something surely runs: the next tap pauses, it never starts more
  const off = !blocked && !some && (!now.enabled || now.status === "paused");
  const needs = blocked || (!off && !some && jobState({ ...job, ...now }) === "needs");
  // the place that fixes what is missing (the action's link): the number, WhatsApp, billing; any other need opens the job
  const gate = now.planGate;
  // things that wait for the owner are decided on Today, not on the job's settings page (owner, 27 Dec 2026): "Review" opens the waiting visits there, or the list of callers who asked for a person
  const listed = !gate && job.needsYou > 0 && now.status !== "failed" ? WAITS_ON_TODAY[job.kind] : undefined;
  const fixHref = gate ? gateHref(base, gate) : href;
  const fixLabel = gate ? t(`jobs.line.act.${gate}`) : t("jobs.line.review");

  // the ONE status sentence: what is true now, never a line from another state. The API's own result line is used when it says something ("2 messages need a template to go out"); the generic
  // "Working on it" is never shown (it said that under a Paused pill): a plain state word takes its place.
  const result = resultSentence(t, now.result);
  const generic = result === t("jobs.res.other");
  const ran = job.lastRunAt ? fmtDay(job.lastRunAt) : "";
  const why = off || some ? offReason(job.kind, now.result.code) : undefined;
  const said = off
    ? why && !generic
      ? result
      : ran
        ? t("jobs.line.paused_ran", { day: ran })
        : t("jobs.line.paused")
    : needs
      ? gate
        ? t(jobGateKey(gate))
        : !generic
          ? result
          : now.status === "failed"
            ? t("jobs.status.failed")
            : t(jobStatusWords({ ...now, kind: job.kind, needsYou: job.needsYou }), { n: job.needsYou })
      : generic
        ? t("jobs.status.running")
        : result;
  const status = stuck && off ? t("jobs.line.still_off", { why: said === t("jobs.line.paused") ? "" : said }).trim() : some ? `${gate ? `${said}. ` : ""}${t(`jobs.line.some_on.${some}`)}` : said;

  // the AI Team page: the JOB is the title ("Call every new enquiry right away") and who does it stands under it, so a job never looks like an AI employee, whose card carries a person's name (planner, 25 Dec 2026)
  const does = plain ? words[`jobs.sentence.${job.kind}`] : undefined; // (a job the owner made in own words has no such line: its state line stays)

  const name = does ?? called;

  return (
    <div
      ref={box}
      tabIndex={-1}
      data-job={job.id}
      data-job-kind={job.kind}
      data-part="job-card"
      data-state={off ? "off" : needs ? "needs" : "running"}
      className={`flex h-full min-w-0 flex-col justify-center rounded-xl border bg-surface p-4 text-left outline-none ${needs ? "border-ink" : "border-line"}`}
    >
      <div className={`flex gap-3 ${needs || off || some ? "flex-col sm:flex-row sm:items-center" : "items-center"}`}>
        <div className="flex min-w-0 flex-1 items-center gap-3">
        <Icon aria-hidden="true" data-k={JOB_CATEGORY[job.kind]} className="mt-0.5 size-6 shrink-0" strokeWidth={1.8} />
        <Link href={href} prefetch={false} className="flex min-w-0 flex-1 flex-col items-start gap-1 no-underline">
          <span className="block text-[17px] font-semibold leading-snug text-ink">{name}</span>
          {does ? (
            <span data-part="job-who" className="block text-[15px] leading-snug text-muted">
              {called}
            </span>
          ) : null}
          {(does && !needs && !off && !some) || (lost && off) ? null : (
          <span data-part="job-status" className="flex items-start gap-2 text-[15px] leading-snug text-muted">
            <span aria-hidden="true" className={`mt-[7px] size-2 shrink-0 rounded-full ${needs ? "bg-brand" : off ? "border border-muted" : "bg-green-text"}`} />
            <span role={stuck && off ? "alert" : undefined} className={needs || (stuck && off) ? "font-medium text-brand-text" : ""}>{status}</span>
          </span>
          )}
          {!plain && job.speaks ? <SpeaksChips speaks={job.speaks} t={t} words={words} /> : null}
          {error ? (
            <span role="alert" className="block text-sm text-red-text">
              {error}
            </span>
          ) : null}
        </Link>
        </div>
        {needs ? (
          gate && !actions ? null : (
            listed ? (
              // (a plain link: on Today itself the browser only moves the hash, and the list listens to it)
              <a href={`${base}#${listed}`} data-part="job-review" className={`${act} border-ink no-underline`}>
                {fixLabel}
              </a>
            ) : (
              <Link href={fixHref} prefetch={false} className={`${act} border-ink no-underline`}>
                {fixLabel}
              </Link>
            )
          )
        ) : !actions ? (
          // who may not change it reads how it stands, with no control that never works
          off || some ? null : <span data-part="job-state" className="shrink-0 text-sm font-semibold text-green-text">{t("jobs.sw.on")}</span>
        ) : off || some ? (
          why === "setup" ? (
            <Link href={href} prefetch={false} data-part="job-setup" className={`${act} border-edge no-underline`}>
              {t("jobs.set.b.con.setup")}
            </Link>
          ) : why === "wait" || why === "pause" || ask || partly ? null : (
            <button type="button" disabled={busy} onClick={() => (ASKS.includes(job.kind) ? setAsk(true) : void change(true))} className={`write-ctl ${act} border-edge disabled:opacity-60`}>
              {t("jobs.line.turn_on")}
            </button>
          )
        ) : (
          <StatusSwitch on label={name} onText={t("jobs.sw.on")} offText={t("jobs.sw.off")} busy={busy || ask} onChange={() => (asksOff(job.kind) ? setAsk(true) : void change(false))} />
        )}
        {(some || (off && why === "pause" && !held)) && actions && !ask ? (
          <button type="button" disabled={busy} onClick={() => void change(false)} data-part="job-pause-all" className={`write-ctl ${act} border-ink disabled:opacity-60`}>
            {t(some ? "jobs.line.pause_all" : "jobs.line.pause")}
          </button>
        ) : null}
      </div>
      {ask && (off || some) && !gate ? (
        <AskOn
          name={name}
          question={t(`jobs.line.ask.${job.kind}`)}
          yes={t("jobs.line.turn_on")}
          no={t("jobs.dnc.add.cancel")}
          onYes={() => {
            box.current?.focus(); // the button goes away: the focus stays in this row
            setAsk(false);
            void change(true);
          }}
          onNo={() => {
            box.current?.focus();
            setAsk(false);
          }}
        />
      ) : null}
      {ask && !off && !some && !needs && asksOff(job.kind) ? (
        <AskOn
          name={name}
          question={t("jobs.line.off.ask")}
          yes={t("jobs.line.off.yes")}
          no={t("jobs.line.off.no")}
          onYes={() => {
            box.current?.focus();
            setAsk(false);
            void change(false);
          }}
          onNo={() => {
            box.current?.focus();
            setAsk(false);
          }}
        />
      ) : null}
      {lost ? <LostNote text={t("jobs.line.lost")} look={t("jobs.line.look")} busy={busy} onLook={look} /> : null}
    </div>
  );
}
