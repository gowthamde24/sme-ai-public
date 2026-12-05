import Link from "next/link";
import type { ReactNode } from "react";

import { PageTop } from "../parts";
import { pageMain } from "../ui";
import { SetUpForMe, type SetupBox } from "./SetUpForMe";
import { makeT, type Words } from "../words";

/**
 * The pieces every "Connect your tools" step screen is made of (docs/contracts/connectors-v2.md, direction A): a plain numbered list in ONE box, the step you are on open and the others as a grey heading, the exact thing to copy
 * in a quiet box, a result in plain words, and the technical word in one small line at the end. No progress bar, no cards. Presentational only: no data, no script.
 */
export type StepState = "now" | "later" | "done";

export function StepScreen({ words, base, title, sub, aside, setupTool, setupBox = null, children }: { words?: Words; base: string; title: string; sub: string; aside: string[]; /** the tool of this guide: "Have us set it up" at its bottom */ setupTool?: string; /** "Have us set it up" can store a request: the action and each tool's state */ setupBox?: SetupBox | null; children: ReactNode }) {
  const t = makeT(words);
  return (
    <main className={pageMain} data-part="connect-steps">
      <Link href={`${base}/lead-sources`} className="inline-flex min-h-11 items-center text-sm font-semibold text-ink underline underline-offset-4">
        ‹ {t("cx.title")}
      </Link>
      <PageTop title={title} sub={sub} />
      <div className="mt-5 grid max-w-[980px] gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,600px)_300px] lg:items-start">
        <div className="min-w-0">
          {children}
          {setupTool ? <div className="mt-6 border-t border-line pt-3"><SetUpForMe tool={setupTool} words={words} box={setupBox} /></div> : null}
        </div>
        <aside aria-labelledby="cx-aside" className="min-w-0 lg:pt-1">
          <p id="cx-aside" role="heading" aria-level={2} className="m-0 mb-2 text-xs font-bold uppercase tracking-[0.07em] text-muted">
            {t("cx.s.aside")}
          </p>
          {aside.map((line) => (
            <p key={line} className="m-0 mb-2.5 text-base text-ink">
              {line}
            </p>
          ))}
        </aside>
      </div>
    </main>
  );
}

export function Steps({ children }: { children: ReactNode }) {
  return <ol className="m-0 list-none rounded-xl border border-line bg-surface p-0">{children}</ol>;
}

export function Step({ n, title, state, words, children }: { n: number; title: string; state: StepState; words?: Words; children?: ReactNode }) {
  const t = makeT(words);
  return (
    <li className="border-t border-line px-4 py-4 first:border-t-0" data-step={n} data-state={state} aria-current={state === "now" ? "step" : undefined}>
      <h2 className={`m-0 text-base ${state === "later" ? "font-semibold text-muted" : "font-bold text-ink"}`}>
        <span className="mr-1.5">{n}.</span>
        {title}
        {state === "done" ? <span className="ml-2 text-sm font-semibold text-green-text">{t("cx.s.done")}</span> : null}
      </h2>
      {state === "now" ? <div className="mt-2 flex flex-col gap-3">{children}</div> : null}
    </li>
  );
}

/** The result of a Test it, in plain words: what happened and, when nothing arrived, why. */
export function Result({ ok, title, why, children }: { ok: boolean; title: string; why?: string | null; whyLabel?: string; children?: ReactNode }) {
  return (
    <div role="status" data-part="test-result" data-ok={ok} className={`rounded-lg border p-3 ${ok ? "border-green-text bg-green-bg text-green-text" : "border-amber-text bg-surface text-ink"}`}>
      <p className={`m-0 text-base font-bold ${ok ? "" : "text-amber-text"}`}>{title}</p>
      {why ? <p className="m-0 mt-1 text-base">{why}</p> : null}
      {children}
    </div>
  );
}

export function TechLine({ words, text }: { words?: Words; text: string }) {
  const t = makeT(words);
  return (
    <p className="m-0 mt-3 text-xs text-muted">
      {t("cx.s.tech")} {text}
    </p>
  );
}
