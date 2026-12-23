"use client";

import { StatusSwitch } from "../ds/StatusSwitch";
import Link from "next/link";
import { useState } from "react";

import { OFF_REASONS, fmtDay, resultSentence } from "@/lib/jobs/result";
import { jobGateKey, jobNameKey, jobState, jobStatusWords, type Job, type JobResult } from "@/lib/jobs/types";

import { ICON, SpeaksChips, type JobActions } from "./JobRow";
import { makeT, type Words } from "../words";

/**
 * One job as a line of the OPEN list (owner chose the open layout, 24 Nov): the name, ONE honest status line (a dot and a sentence: orange only where the owner must act), and ONE action: Review (it
 * needs you), Turn on (it is paused), Set up (it was never set up) or the switch (it is running). An off job says WHY it is off, in the API's own reason; where no button can help there is none. No icon tile, no pill, no card: the line sits on the page between hairlines (the list draws them). Today keeps its own JobRow.
 * The words come from `jobs.*`; the status never says "Working on it" for a job that is off.
 */
/** The category colour of a job's bare line icon (design system, CATEGORY COLOURS): calls blue, chats green, visits violet, offers gold, finding teal. */
export const JOB_CATEGORY: Record<Job["kind"], "call" | "chat" | "visit" | "offer" | "find"> = { speed_to_lead: "call", answer_calls: "call", followups: "chat", store_visits: "visit", offers: "offer", researcher: "find", payment_reminders: "chat", custom: "chat" };

/** Turning these on makes real calls or answers customers, so it is asked once first (owner's review, 23 Dec 2026). */
const ASKS: readonly Job["kind"][] = ["speed_to_lead", "answer_calls"];
/** A job that was just switched, before (or without) the API's own word on it. */
const NO_RESULT: JobResult = { code: "", params: {} };
const act = "inline-flex min-h-11 shrink-0 items-center self-start rounded-lg border bg-surface px-4 text-[15px] font-semibold text-ink sm:self-center";

export function JobLine({ job, words, base, actions, plain = false }: { job: Job; words: Words; base: string; actions: JobActions | null; /** the AI Team page: one plain line that says what the job does; the state only when it is not simply running (Today keeps the results) */ plain?: boolean }) {
  const Icon = ICON[job.kind];
  const t = makeT(words);
  const [now, setNow] = useState({ enabled: job.enabled, status: job.status, result: job.result, planGate: job.planGate });
  const [ask, setAsk] = useState(false);
  const [stuck, setStuck] = useState(false); // Turn on was pressed and the job is still off
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const name = job.customName ?? t(jobNameKey(job.kind));
  const href = `${base}/jobs/${job.id}`;
  const blocked = now.planGate !== null; // something is missing: the job cannot run, so it is never plain Paused
  const off = !blocked && (!now.enabled || now.status === "paused");
  const needs = blocked || (!off && jobState({ ...job, ...now }) === "needs");
  // the place that fixes what is missing (the action's link): the number, WhatsApp, billing; any other need opens the job
  const gate = now.planGate;
  const fixHref = gate === "no_number" ? `${base}/phone-number` : gate === "no_whatsapp" ? `${base}/integrations` : gate === "minutes_used" || gate === "billing_blocked" ? `${base}/billing` : href;
  const fixLabel = gate ? t(`jobs.line.act.${gate}`) : t("jobs.line.review");

  async function change(next: boolean) {
    if (!actions) return;
    const before = now;
    setAsk(false);
    setStuck(false);
    setNow({ ...before, enabled: next, status: next ? (before.status === "paused" ? "running" : before.status) : "paused", result: NO_RESULT });
    setBusy(true);
    setError(null);
    const r = await actions.setEnabled(job.id, next);
    setBusy(false);
    if (!r.ok) {
      setNow(before);
      setError(r.error);
      return;
    }
    setNow({ enabled: r.data.enabled, status: r.data.status, result: r.data.result ?? NO_RESULT, planGate: r.data.planGate === undefined ? before.planGate : r.data.planGate });
    setStuck(next && !r.data.enabled);
  }

  // the ONE status sentence: what is true now, never a line from another state. The API's own result line is used when it says something ("2 messages need a template to go out"); the generic
  // "Working on it" is never shown (it said that under a Paused pill): a plain state word takes its place.
  const result = resultSentence(t, now.result);
  const generic = result === t("jobs.res.other");
  const ran = job.lastRunAt ? fmtDay(job.lastRunAt) : "";
  const why = off ? OFF_REASONS[now.result.code] : undefined;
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
  const status = stuck && off ? t("jobs.line.still_off", { why: said }) : said;

  const does = plain ? words[`jobs.sentence.${job.kind}`] : undefined; // (a job the owner made in own words has no such line: its state line stays)

  return (
    <div
      data-job={job.id}
      data-job-kind={job.kind}
      data-part="job-card"
      data-state={off ? "off" : needs ? "needs" : "running"}
      className={`flex h-full min-w-0 flex-col justify-center rounded-xl border bg-surface p-4 text-left ${needs ? "border-ink" : "border-line"}`}
    >
      <div className={`flex gap-3 ${needs || off ? "flex-col sm:flex-row sm:items-center" : "items-center"}`}>
        <div className="flex min-w-0 flex-1 items-center gap-3">
        <Icon aria-hidden="true" data-k={JOB_CATEGORY[job.kind]} className="mt-0.5 size-6 shrink-0" strokeWidth={1.8} />
        <Link href={href} prefetch={false} className="flex min-w-0 flex-1 flex-col items-start gap-1 no-underline">
          <span className="block text-[17px] font-semibold leading-snug text-ink">{name}</span>
          {does ? (
            <span data-part="job-does" className="block text-[15px] leading-snug text-muted">
              {does}
            </span>
          ) : null}
          {does && !needs && !off ? null : (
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
          <Link href={fixHref} prefetch={false} className={`${act} border-ink no-underline`}>
            {fixLabel}
          </Link>
        ) : off ? (
          why === "setup" ? (
            <Link href={href} prefetch={false} data-part="job-setup" className={`${act} border-edge no-underline`}>
              {t("jobs.set.b.con.setup")}
            </Link>
          ) : why === "wait" || ask ? null : (
            <button type="button" disabled={busy || !actions} onClick={() => (ASKS.includes(job.kind) ? setAsk(true) : void change(true))} className={`write-ctl ${act} border-edge disabled:opacity-60`}>
              {t("jobs.line.turn_on")}
            </button>
          )
        ) : (
          <StatusSwitch on label={name} onText={t("jobs.sw.on")} offText={t("jobs.sw.off")} busy={busy || !actions} onChange={() => void change(false)} />
        )}
      </div>
      {ask && off ? (
        <div role="group" aria-label={name} data-part="job-ask" className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <p role="status" className="m-0 w-full text-[15px] text-ink">
            {t(`jobs.line.ask.${job.kind}`)}
          </p>
          <button type="button" autoFocus onClick={() => void change(true)} className={`write-ctl ${act} border-ink`}>
            {t("jobs.line.turn_on")}
          </button>
          <button type="button" onClick={() => setAsk(false)} className={`${act} border-edge`}>
            {t("jobs.dnc.add.cancel")}
          </button>
        </div>
      ) : null}
    </div>
  );
}
