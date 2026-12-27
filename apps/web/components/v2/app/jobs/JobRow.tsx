"use client";

import { AudioLines, Gift, Languages, MessageCircle, Phone, Search, Sparkles, Store, Wallet, Zap } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { offReason, resultSentence } from "@/lib/jobs/result";
import { CHIP_TONE, jobGateKey, jobNameKey, jobStatusWords, type Job, type JobKind, type JobSpeaks, type JobSwitched } from "@/lib/jobs/types";

import { JobChip } from "../ds/JobChip";
import { StatusSwitch } from "../ds/StatusSwitch";
import type { Reply } from "../cc/kit";
import { makeT, type Say, type Words } from "../words";
import { ASKS, asksOff, AskOn, LostNote } from "./AskOn";
import { GateNote } from "./GateNote";
import { useJobSwitch } from "./useJobSwitch";

export type JobActions = { setEnabled: (jobId: string, enabled: boolean) => Promise<Reply<JobSwitched>>; /** How the switch stands now (read only). */ look?: (jobId: string) => Promise<Reply<JobSwitched>> };

export const ICON: Record<JobKind, typeof Zap> = { speed_to_lead: Zap, answer_calls: Phone, followups: MessageCircle, store_visits: Store, offers: Gift, researcher: Search, payment_reminders: Wallet, custom: Sparkles };

const pc = "inline-flex h-6 items-center gap-1.5 whitespace-nowrap rounded border border-line bg-surface px-2.5 text-[12.5px] font-semibold text-ink";
/** How a named job sounds: its language, its voice and the number it speaks from, as small outline chips (a word we do not know is left out, never shown as a code). */
export function SpeaksChips({ speaks, t, words }: { speaks: JobSpeaks; t: Say; words: Words }) {
  const lang = speaks.language ? (words[`jobs.page.lang.${speaks.language}`] ? t(`jobs.page.lang.${speaks.language}`) : null) : null;
  const num = speaks.number ? t(words[`jobs.page.number.${speaks.number}`] ? `jobs.page.number.${speaks.number}` : "jobs.page.number.other") : null;
  // the chip shows the voice's NAME ("Ramya", sent with the voice); an id with no name is left out, never shown as a code
  const voice = speaks.voiceName ? t("jobs.page.voice", { name: speaks.voiceName }) : null;
  if (!lang && !voice && !num) return null;
  return (
    <span data-part="job-speaks" className="mt-1.5 flex flex-wrap items-center gap-1.5">
      {lang ? (
        <span data-chip="language" className={pc}>
          <Languages aria-hidden="true" className="size-3.5 text-muted" />
          {lang}
        </span>
      ) : null}
      {voice ? (
        <span data-chip="voice" className={pc}>
          <AudioLines aria-hidden="true" className="size-3.5 text-muted" />
          {voice}
        </span>
      ) : null}
      {num ? (
        <span data-chip="number" className={pc}>
          <Phone aria-hidden="true" className="size-3.5 text-muted" />
          {num}
        </span>
      ) : null}
    </span>
  );
}

/**
 * One job as a compact row (phone density v2): its icon, its name (the plain job name, or the one the owner gave it), the ONE result line, and a solid chip when it needs a look (waiting, failed, done, paused); a failed job carries its fix as a button.
 * The words open the job's page; the switch stops or starts only this job. The words come from `jobs.*` (the API sends codes and numbers, never prose).
 */
export function JobRow({ job, words, base, actions, chips = false }: { job: Job; words: Words; base: string; actions: JobActions | null; /** the Jobs page draws the language, voice and number chips of a job that has them (Today does not) */ chips?: boolean }) {
  const t = makeT(words);
  const { now, held, busy, error, lost, stuck, change, look } = useJobSwitch(job, actions && ((next) => actions.setEnabled(job.id, next)), actions?.look && (() => actions.look!(job.id)));
  const [ask, setAsk] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const Icon = ICON[job.kind];
  const name = job.customName ?? t(jobNameKey(job.kind));
  const href = `${base}/jobs/${job.id}`;
  const showChip = now.status !== "running" && now.status !== "paused" /* the switch says "Off" */ && !now.someOn && !(lost && !now.enabled);

  const close = () => {
    setAsk(false);
    box.current?.focus();
  };
  const some = now.someOn;
  // off and something is missing, or a switch cannot help (offReason): no switch, the row opens the job's page, which has the way on
  const why = now.enabled || now.planGate ? undefined : offReason(job.kind, now.result.code);
  const stays = !now.enabled && (now.planGate !== null || why === "setup" || why === "wait");
  const line = now.result.code || now.status === job.status ? now.result : job.result;
  const said = !now.enabled && !line.code ? "" : resultSentence(t, line); // the switch beside it says "Off" already

  return (
    <div ref={box} tabIndex={-1} data-job={job.id} data-job-kind={job.kind} className="px-4 py-2.5 outline-none">
      <div className="flex items-center gap-3">
      <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-bg text-brand-text">
        <Icon className="size-[18px]" />
      </span>
      {/* the shared tap-target rule (`main a` = inline-flex, a row) would put the name, the result line and the chips side by side: this link stacks them (staging, 20 Nov: rows were squeezed into columns on a phone) */}
      <Link href={href} prefetch={false} className="flex min-w-0 flex-1 flex-col items-start justify-center no-underline">
        <span className="block text-[15px] font-semibold leading-snug text-ink max-md:line-clamp-2">{name}</span>
        {job.customName ? null : <span className="block text-[12.5px] leading-snug text-muted" data-part="job-sentence">{t(`jobs.sentence.${job.kind}`)}</span>}
        <span data-part="job-result" className="block text-[12.5px] leading-snug text-muted">{some ? t(`jobs.line.some_on.${some}`) : lost && !now.enabled ? null : said || null}</span>
        {chips && job.speaks ? <SpeaksChips speaks={job.speaks} t={t} words={words} /> : null}
        {now.planGate ? <GateNote gate={now.planGate} t={t} className="mt-1" /> : null}
        {showChip || job.fix ? (
          <span className="mt-1.5 flex flex-wrap items-center gap-2">
            {showChip ? <JobChip tone={now.status === job.status ? CHIP_TONE[job.status] : CHIP_TONE[now.status]}>{t(jobStatusWords({ ...now, kind: job.kind, needsYou: job.needsYou }), { n: job.needsYou })}</JobChip> : null}
            {job.fix ? <span className="inline-flex min-h-9 items-center rounded-lg border border-edge bg-surface px-3 text-sm font-semibold text-ink">{t(`jobs.fix.${job.fix.code}`, { n: job.fix.count })}</span> : null}
          </span>
        ) : null}
        {error || stuck ? (
          <span role="alert" className="mt-1 block text-sm text-red-text">
            {error ?? t("jobs.line.still_off", { why: now.planGate ? t(jobGateKey(now.planGate)) : said }).trim()}
          </span>
        ) : null}
      </Link>
      {some || why === "pause" ? (
        actions && (some || !held) ? (
          <button type="button" disabled={busy} onClick={() => void change(false)} data-part="job-pause-all" className="write-ctl inline-flex min-h-11 shrink-0 items-center rounded-lg border border-ink bg-surface px-3 text-sm font-semibold text-ink disabled:opacity-60">
            {t(some ? "jobs.line.pause_all" : "jobs.line.pause")}
          </button>
        ) : null
      ) : actions && !stays ? (
        <StatusSwitch label={name} on={now.enabled} busy={busy || ask} onChange={(next) => ((next ? ASKS.includes(job.kind) : asksOff(job.kind)) ? setAsk(true) : void change(next))} onText={t("jobs.sw.on")} offText={t("jobs.sw.off")} />
      ) : (
        <span data-part="job-state" className={`shrink-0 text-sm font-semibold ${now.enabled ? "text-green-text" : "text-muted"}`}>{t(now.enabled ? "jobs.sw.on" : "jobs.sw.off")}</span>
      )}
      </div>
      {ask && !now.enabled ? (
        <AskOn
          name={name}
          question={t(`jobs.line.ask.${job.kind}`)}
          yes={t("jobs.line.turn_on")}
          no={t("jobs.dnc.add.cancel")}
          onYes={() => {
            close();
            void change(true);
          }}
          onNo={close}
        />
      ) : null}
      {ask && now.enabled && !some && asksOff(job.kind) ? (
        <AskOn
          name={name}
          question={t("jobs.line.off.ask")}
          yes={t("jobs.line.off.yes")}
          no={t("jobs.line.off.no")}
          onYes={() => {
            close();
            void change(false);
          }}
          onNo={close}
        />
      ) : null}
      {lost ? <LostNote text={t("jobs.line.lost")} look={t("jobs.line.look")} busy={busy} onLook={look} /> : null}
    </div>
  );
}
