import Link from "next/link";

import { cardBox } from "../../../Card";
import { btnMainLink, btnQuiet } from "../../../ui";
import { makeT, type Words } from "../../../words";
import { doneCount, type StartedStep } from "./steps";

/**
 * "Get started" (9 Dec 2026, owner: the checklist was a tiny chip inside the dark band, nobody saw it): a real card under the band while steps are left. A progress line, the steps in order, each with what it is for,
 * how long it takes and ONE button that opens the right screen; a finished step says Done; the next one is marked. "Hide" puts it away for good (the same server action the chip used). A server component: no script.
 */
export function GetStartedCard({ steps, words, dismiss }: { steps: readonly StartedStep[]; words: Words; dismiss: () => Promise<void> }) {
  const t = makeT(words);
  const done = doneCount(steps);
  const next = steps.find((s) => !s.done && !(s.waiting));
  return (
    <section data-part="get-started" aria-labelledby="get-started-h" className={`${cardBox} order-1 mt-4 flex min-w-0 flex-col gap-4`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="get-started-h" className="m-0 text-[20px] font-bold text-ink">{t("tv6.gs.title")}</h2>
          <p className="m-0 mt-1 text-[15px] text-muted">{t("tv6.gs.progress", { done: String(done), total: String(steps.length) })}</p>
        </div>
        <form action={dismiss}>
          <button type="submit" className="min-h-11 rounded-md px-2 text-[14px] font-semibold text-muted hover:text-ink">{t("tv6.chip.hide")}</button>
        </form>
      </div>
      <progress className="h-2 w-full appearance-none overflow-hidden rounded-full [&::-webkit-progress-bar]:bg-surface-2 [&::-webkit-progress-value]:bg-brand-text [&::-moz-progress-bar]:bg-brand-text" max={steps.length} value={done} aria-label={t("tv6.gs.title")} />
      <ol className="m-0 flex list-none flex-col divide-y divide-line p-0">
        {steps.map((s, i) => (
          <li key={s.id} data-step={s.id} data-done={s.done ? "" : undefined} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3">
            <div className="flex min-w-0 flex-1 items-start gap-3">
              <span aria-hidden="true" className={`mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-full text-[14px] font-bold ${s.done ? "bg-green-bg text-green-text" : "border border-line text-muted"}`}>{s.done ? "✓" : i + 1}</span>
              <div className="min-w-0">
                <p className="m-0 text-[17px] font-semibold text-ink">{t(`tv6.d1.step.${s.id}`)}</p>
                <p className="m-0 text-[14px] text-muted">
                  {s.waiting ? <span data-part="step-waiting">{t(`tv6.d1.waiting.${s.id}` as "tv6.d1.waiting.phone")}</span> : <>{t(`tv6.d1.desc.${s.id}`)} · {t("tv6.d1.min", { n: String(s.minutes) })}{s.optional ? ` · ${t("tv6.d1.optional")}` : ""}</>}
                </p>
              </div>
            </div>
            {s.done ? (
              <span className="text-[14px] font-semibold text-green-text">{t("tv6.d1.done")}</span>
            ) : (
              <Link href={s.href} className={next && next.id === s.id ? btnMainLink : btnQuiet}>{t("tv6.gs.open")}</Link>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
