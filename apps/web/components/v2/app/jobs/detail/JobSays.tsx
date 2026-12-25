"use client";

import Link from "next/link";

import type { JobSays, JobSetting } from "@/lib/jobs/detail";

import type { Say } from "../../words";
import { SayChange } from "./LazyJobLists";
import { SettingLineView } from "./SettingLines";
import { jobBtnQuiet, jobCard, jobH2 } from "./types";

/**
 * The words that go to the customer, with the real business name and the AI disclosure (composed by the API; the page only shows them) and the language choice. Incoming calls open with the greeting of My assistant > Voice & tone: "Change" opens that box in the language shown
 * (`greetingHref`, null = this person or this job cannot). A call it makes opens with a standard line that no setting holds, so the card says so. "Change by saying it" stands beside it: the assistant changes the same greeting (25 Dec 2026).
 */
export function JobSaysCard({ says, language, values, t, disabled, byKey, greetingHref = null, fixed = false, onChange }: { says: readonly JobSays[]; language: JobSetting | undefined; values: Readonly<Record<string, string>>; t: Say; disabled: boolean; byKey: ReadonlyMap<string, JobSetting>; greetingHref?: string | null; /** a call this member makes: the first line is the standard one */ fixed?: boolean; onChange: (key: string, value: string) => void }) {
  const chosen = values.language ?? "customer";
  const entry = says.find((s) => s.language === chosen) ?? says[0];
  return (
    <section data-part="job-says" className={jobCard}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className={jobH2}>{t("jobs.page.says")}</h2>
        {greetingHref && entry && !disabled ? (
          <span className="flex flex-wrap items-center gap-2">
            <SayChange t={t} />
            <Link href={`${greetingHref}&greeting=${entry.language}`} prefetch={false} data-part="says-edit" className={`${jobBtnQuiet} no-underline`}>
              {t("jobs.page.says_edit")}
            </Link>
          </span>
        ) : null}
      </div>
      {entry ? (
        <div className="mt-3">
          <p className="m-0 mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
            {t(`jobs.job.ch.${entry.channel}`)} · {t(`jobs.opt.language.${entry.language}`)}
          </p>
          <p data-part="bubble" className="m-0 rounded-xl rounded-tl-sm border border-line bg-surface-2 px-3.5 py-3 text-[15px] leading-relaxed text-ink">
            “{entry.text}”
          </p>
          {fixed && entry.channel === "call" && !disabled ? <p data-part="says-fixed" className="m-0 mt-2 text-sm text-muted">{t("jobs.page.says_fixed")}</p> : null}
        </div>
      ) : null}
      {language ? (
        <div className="mt-2">
          <SettingLineView line={{ id: "language", keys: ["language"] }} byKey={byKey} values={values} t={t} disabled={disabled} onChange={onChange} />
        </div>
      ) : null}
    </section>
  );
}
