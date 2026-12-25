"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { Lang } from "@/i18n/lang";

import { say, type TodayWords } from "../today/today-words";
import type { SetupWizard as SetupWizardType } from "./SetupWizard";
import { stepIndex, stepsOf, type GuidedLocal, type StepId } from "./guided-steps";
import { readGuided, subscribeGuided, writeGuided } from "./guided-store";
import { readLocal, subscribeLocal, writeLocal } from "./setup-store";
import type { Local } from "./setup-logic";
import type { SetupActions, SetupFacts } from "./types";

export type Progress = "none" | "started" | "done" | "skipped";

// The wizard (its questions, the hours, the orb, the language choice) is a chunk of its own: the page's first script is only this file and the two small memories, so /setup opens fast; the same "getting things
// ready" line stands in for the moment it takes. `preloadGuidedWizard` lets a test (or a caller that knows) have it ready.
let loaded: typeof SetupWizardType | null = null;
export function preloadGuidedWizard(): Promise<void> {
  return import("./SetupWizard").then((m) => {
    loaded = m.SetupWizard;
  });
}

const waiting = (words: TodayWords) => (
  <div role="status" aria-live="polite" data-setup="loading" className="flex min-h-[40dvh] items-center justify-center text-base text-muted">
    {say(words, "setup.loading")}
  </div>
);

/**
 * The guided setup on its own page (/app/tenants/[id]/setup; guided setup v1, owner 22 Dec 2026), for any business type and any look of Today. It opens at `q` (a question Today's checklist asked for), else at the
 * step this device remembers (guided-store.ts), else at the first one. Opening it again after finishing or skipping never makes it "new" again: only the step moves. What the first-run setup on Today also
 * reads (finished, skipped, the hours and the saree done, the assistant step seen) is written to its memory (setup-store.ts); the guided questions keep their own (guided-store.ts). "Set up later" goes back to
 * Today; Today's button learns how far the Owner got through `mark` (a cookie the server reads).
 */
export function GuidedSetup({ tenantId, base, lang, facts, words, actions, q = null, progress = "none", mark, missing = null, start = null, door = null }: { /** the way to the four ticks, for the last screen */ door?: React.ReactNode; tenantId: string; base: string; lang: Lang; facts: SetupFacts; words: TodayWords; actions: SetupActions; /** the question to open (`?q=`), already checked by the page */ q?: StepId | null; progress?: Progress; mark?: (state: Exclude<Progress, "none">) => Promise<unknown>; missing?: React.ReactNode; /** the "one go" start (OneGoEntry) on the first screen; null when the API has no draft */ start?: React.ReactNode }) {
  const router = useRouter();
  const local = React.useSyncExternalStore(subscribeLocal, () => readLocal(tenantId), () => null);
  const gs = React.useSyncExternalStore(subscribeGuided, () => readGuided(tenantId), () => null);
  const [Wizard, setWizard] = React.useState<typeof SetupWizardType | null>(() => loaded);
  React.useEffect(() => {
    if (Wizard) return;
    let live = true;
    void preloadGuidedWizard().then(() => live && setWizard(() => loaded));
    return () => {
      live = false;
    };
  }, [Wizard]);
  const [view, setView] = React.useState<number | null>(null); // the step moved to on this page
  const told = React.useRef<Progress>(progress);
  const tell = (state: Exclude<Progress, "none">) => {
    if (!mark || told.current === state || (state === "started" && told.current !== "none")) return;
    told.current = state;
    void mark(state);
  };
  if (local === null || gs === null || !Wizard) return waiting(words);
  const steps = stepsOf(facts);
  const asked = q !== null ? steps.indexOf(q) : -1;
  const step = view ?? (asked >= 0 ? asked : local.state === "new" || local.state === "dismissed" ? stepIndex(steps, gs.at) : 0);
  return (
    <Wizard
      base={base}
      lang={lang}
      facts={facts}
      local={local}
      gs={gs}
      setGs={(p: Partial<GuidedLocal>) => void writeGuided(tenantId, p)}
      words={words}
      actions={actions}
      step={step}
      goTo={(next: number, p?: Partial<Local>) => {
        const clamped = Math.min(Math.max(next, 0), steps.length - 1);
        setView(clamped);
        writeGuided(tenantId, { at: steps[clamped] });
        if (p) writeLocal(tenantId, p); // the hours or the saree done, the assistant step seen; the state stays what it is ("done" and "skipped" are kept)
        if (clamped > 0) tell("started");
      }}
      onSkip={() => {
        writeLocal(tenantId, { state: "skipped" });
        tell("skipped");
        router.push(base);
      }}
      onFinish={() => {
        writeLocal(tenantId, { state: "done", step: 0 });
        writeGuided(tenantId, { at: null });
        tell("done");
      }}
      missing={missing}
      start={start}
      door={door}
    />
  );
}
