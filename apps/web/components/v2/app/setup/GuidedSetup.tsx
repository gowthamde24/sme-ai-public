"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { Lang } from "@/i18n/lang";

import { say, type TodayWords } from "../today/today-words";
import { SetupWizard } from "./SetupWizard";
import { stepIndex, stepsOf, type Local, type StepId } from "./setup-logic";
import { readLocal, subscribeLocal, writeLocal } from "./setup-store";
import type { SetupActions, SetupFacts } from "./types";

export type Progress = "none" | "started" | "done" | "skipped";

/**
 * The guided setup on its own page (/app/tenants/[id]/setup; guided setup v1, owner 22 Dec 2026): the same wizard and the same memory of this device as the first-run setup on Today, for any business type and
 * any look of Today. It opens at `q` (a question Today's checklist asked for), else at the step this device remembers, else at the first one. Opening it again after finishing or skipping never makes it "new"
 * again: the device keeps "done" or "skipped" and only the step moves. "Set up later" goes back to Today; Today's button learns how far the Owner got through `mark` (a cookie the server reads).
 */
export function GuidedSetup({ tenantId, base, lang, facts, words, actions, q = null, progress = "none", mark, missing = null, start = null }: { tenantId: string; base: string; lang: Lang; facts: SetupFacts; words: TodayWords; actions: SetupActions; /** the question to open (`?q=`), already checked by the page */ q?: StepId | null; progress?: Progress; mark?: (state: Exclude<Progress, "none">) => Promise<unknown>; missing?: React.ReactNode; /** the "one go" start (OneGoStart) on the first screen; nothing yet */ start?: React.ReactNode }) {
  const router = useRouter();
  const local = React.useSyncExternalStore(
    subscribeLocal,
    () => readLocal(tenantId),
    () => null,
  );
  const [view, setView] = React.useState<number | null>(null); // the step moved to on this page
  const told = React.useRef<Progress>(progress);
  const patch = React.useCallback((p: Partial<Local>) => void writeLocal(tenantId, p), [tenantId]);
  const tell = (state: Exclude<Progress, "none">) => {
    if (!mark || told.current === state || (state === "started" && told.current !== "none")) return;
    told.current = state;
    void mark(state);
  };
  if (local === null) {
    return (
      <div role="status" aria-live="polite" data-setup="loading" className="flex min-h-[40dvh] items-center justify-center text-base text-muted">
        {say(words, "setup.loading")}
      </div>
    );
  }
  const steps = stepsOf(facts);
  const asked = q !== null ? steps.indexOf(q) : -1;
  const step = view ?? (asked >= 0 ? asked : local.state === "new" ? stepIndex(steps, local) : 0);
  return (
    <SetupWizard
      base={base}
      lang={lang}
      facts={facts}
      local={local}
      words={words}
      actions={actions}
      step={step}
      goTo={(next, p) => {
        const clamped = Math.min(Math.max(next, 0), steps.length - 1);
        setView(clamped);
        patch({ step: clamped, at: steps[clamped], ...(p ?? {}) }); // the state stays what it is: "done" and "skipped" are kept
        if (clamped > 0) tell("started");
      }}
      onSkip={() => {
        patch({ state: "skipped" });
        tell("skipped");
        router.push(base);
      }}
      onFinish={() => {
        patch({ state: "done", step: 0, at: null });
        tell("done");
      }}
      missing={missing}
      start={start}
    />
  );
}
