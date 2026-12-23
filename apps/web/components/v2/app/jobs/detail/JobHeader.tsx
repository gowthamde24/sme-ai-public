"use client";

import { Gift, MessageCircle, Pencil, Phone, Search, Sparkles, Store, Wallet, Zap } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { JobKind } from "@/lib/jobs/types";

import type { Say } from "../../words";
import { JobRenameForm } from "./LazyJobLists";
import { jobCard } from "./types";

const ICON: Record<JobKind, typeof Zap> = { speed_to_lead: Zap, answer_calls: Phone, followups: MessageCircle, store_visits: Store, offers: Gift, researcher: Search, payment_reminders: Wallet, custom: Sparkles };

export type HeaderProps = {
  kind: JobKind;
  plainName: string;
  /** The name the owner gave, or null. */
  customName: string | null;
  business: string;
  /** Does this job talk to customers? Only then "Customers hear ..." is shown under the name. */
  talks: boolean;
  what: string;
  t: Say;
  /** Null = the person only reads. */
  canChange: boolean;
  error: string | null;
  /** The state and the switch (JobPower). */
  children: ReactNode;
  onRename: (name: string) => Promise<boolean>;
};

/**
 * The top card of a job's page: its name (tap the name or the pencil to rename: 40 characters at most, empty = the plain name; under the box "Customers hear: ..." as they type), and, as `children`, its state and switch.
 * The name is only a name: customers always hear "the AI assistant of {business}" with it.
 */
export function JobHeader(p: HeaderProps) {
  const { t } = p;
  const Icon = ICON[p.kind];
  const shown = p.customName ?? p.plainName;
  const [editing, setEditing] = useState(false);

  function open() {
    if (p.canChange) setEditing(true);
  }

  return (
    <section data-part="job-header" className={jobCard}>
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-bg text-brand-text">
          <Icon className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          {editing ? null : (
            <div className="flex items-start gap-1">
              <h1 className="m-0 min-w-0 font-display text-[22px] font-bold leading-tight text-ink md:text-2xl">
                {p.canChange ? (
                  <button type="button" onClick={open} className="write-ctl -mx-1 rounded-lg px-1 text-left font-[inherit] text-[inherit] leading-[inherit]">
                    {shown}
                  </button>
                ) : (
                  shown
                )}
              </h1>
              {p.canChange ? (
                <button type="button" onClick={open} aria-label={t("jobs.job.rename")} className="write-ctl -my-1 grid size-10 shrink-0 place-items-center rounded-full text-brand-text">
                  <Pencil aria-hidden="true" className="size-[18px]" />
                </button>
              ) : null}
            </div>
          )}
          {editing ? null : <p className="m-0 mt-1 text-[15px] leading-snug text-muted">{p.what}</p>}
        </div>
      </div>

      {editing ? <JobRenameForm plainName={p.plainName} customName={p.customName} business={p.business} talks={p.talks} t={t} onRename={p.onRename} onClose={() => setEditing(false)} /> : null}

      {p.children}
      {p.error ? (
        <p role="alert" className="m-0 mt-2 text-sm text-red-text">
          {p.error}
        </p>
      ) : null}
    </section>
  );
}
