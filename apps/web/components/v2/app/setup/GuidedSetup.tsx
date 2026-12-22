"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { Lang } from "@/i18n/lang";

import { say, type TodayWords } from "../today/today-words";
import { SetupWizard } from "./SetupWizard";
import { stepIndex, stepsOf, type Local } from "./setup-logic";
import { readLocal, subscribeLocal, writeLocal } from "./setup-store";
import type { SetupActions, SetupFacts } from "./types";

/**
 * The guided setup on its own page (/app/tenants/[id]/setup; guided setup v1, owner 22 Dec 2026): the same wizard and the same memory of this device as the first-run setup on Today, for any business type and
 * any look of Today (the design system v6 does not draw the older wizard on Today). It opens at the step this device remembers; "Set up later" and the last screen go back to Today.
 */
export function GuidedSetup({ tenantId, base, lang, facts, words, actions, missing = null }: { tenantId: string; base: string; lang: Lang; facts: SetupFacts; words: TodayWords; actions: SetupActions; missing?: React.ReactNode }) {
  const router = useRouter();
  const local = React.useSyncExternalStore(
    subscribeLocal,
    () => readLocal(tenantId),
    () => null,
  );
  const patch = React.useCallback((p: Partial<Local>) => void writeLocal(tenantId, p), [tenantId]);
  if (local === null) {
    return (
      <div role="status" aria-live="polite" data-setup="loading" className="flex min-h-[40dvh] items-center justify-center text-base text-muted">
        {say(words, "setup.loading")}
      </div>
    );
  }
  const steps = stepsOf(facts);
  // finished or put away on this device: the page starts again from the first question (each one shows what is already saved)
  const step = local.state === "new" ? stepIndex(steps, local) : 0;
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
        patch({ state: "new", step: clamped, at: steps[clamped], ...(p ?? {}) });
      }}
      onSkip={() => {
        patch({ state: "skipped" });
        router.push(base);
      }}
      onFinish={() => patch({ state: "done", step: 0, at: null })}
      missing={missing}
    />
  );
}
